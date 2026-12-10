"""Scheduling endpoints: generate a timetable via GA/SA, persist it,
and reschedule it after disruptions.
"""

import time
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.algorithms.domain import TimetableState
from app.algorithms.genetic_algorithm import run_ga
from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.reschedule import Disruption, reschedule as run_reschedule
from app.algorithms.simulated_annealing import run_sa
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import AcademicTerm
from app.models.scheduling import Timetable, TimetableEntry
from app.schemas.scheduling_run import (
    DisruptionRequest, GenerateRequest, GenerateResponse,
    RescheduleResponse, TimetableGridResponse, TimetableSummary,
)
from app.services.timetable_service import (
    get_grid, list_timetables, save_timetable,
)

router = APIRouter(prefix="/scheduling", tags=["Scheduling"])
DB = Annotated[AsyncSession, Depends(get_db)]

async def _latest_data_change(db: AsyncSession):
    """Return the max updated_at across tables that affect scheduling."""
    from datetime import datetime
    from sqlalchemy import func
    from app.models.academic import Department, Course, Section
    from app.models.resources import Room, Teacher
    from app.models.scheduling import CourseOffering, TimeSlot, TeacherAvailability

    candidates = []
    for model in (Department, Course, Section, Teacher, Room, TimeSlot,
                  CourseOffering, TeacherAvailability):
        m = (await db.execute(select(func.max(model.updated_at)))).scalar()
        if m is not None:
            candidates.append(m)
    return max(candidates) if candidates else None




async def _load_state_from_timetable(
    db: AsyncSession, timetable_id: int,
) -> tuple[TimetableState, int]:
    """Rebuild a TimetableState from stored TimetableEntry rows."""
    tt = await db.get(Timetable, timetable_id)
    if tt is None:
        raise HTTPException(404, "Timetable not found")

    entries = (await db.execute(
        select(TimetableEntry).where(TimetableEntry.timetable_id == timetable_id)
    )).scalars().all()

    state = TimetableState()
    from app.algorithms.domain import ScheduledSession, SessionType

    # Group by (offering_id, room_id, session_type) so labs collapse back
    # into a single 3-slot ScheduledSession.
    grouped: dict[tuple[int, int, str], list[int]] = {}
    for e in entries:
        key = (e.course_offering_id, e.room_id, e.session_type)
        grouped.setdefault(key, []).append(e.time_slot_id)

    for (offering_id, room_id, session_type), slot_ids in grouped.items():
        slot_ids.sort()
        state.add(ScheduledSession(
            session_id=offering_id * 100 + (50 if session_type == "LAB" else 0),
            offering_id=offering_id,
            course_id=0,
            section_id=0,
            teacher_id=None,
            session_type=SessionType(session_type),
            room_id=room_id,
            slot_ids=tuple(slot_ids),
        ))
    return state, tt.academic_term_id


@router.post("/generate", response_model=GenerateResponse)
async def generate(
    request: GenerateRequest,
    db: DB,
    _: AdminUser,
):
    term = await db.get(AcademicTerm, request.academic_term_id)
    if term is None:
        raise HTTPException(404, "Academic term not found")

    ctx = await load_context(db, request.academic_term_id)
    base, _unplaced = construct(ctx)
    base_penalty = score(base, ctx)["weighted"]

    t0 = time.time()
    if request.algorithm == "SA":
        result = run_sa(ctx, base, iterations=request.iterations, seed=request.seed)
    else:
        result = run_ga(ctx, base, generations=request.generations, seed=request.seed)
    elapsed = time.time() - t0

    violations = validate(result.best_state, ctx)
    penalty = float(score(result.best_state, ctx)["weighted"])

    name = request.name or (
        f"{request.algorithm} {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}"
    )

    tt = await save_timetable(
        db,
        result.best_state,
        name=name,
        algorithm_name=request.algorithm,
        academic_term_id=request.academic_term_id,
        hard_violations=len(violations),
        soft_penalty=penalty,
    )

    return GenerateResponse(
        timetable_id=tt.id,
        name=tt.name,
        algorithm=request.algorithm,
        hard_violations=len(violations),
        soft_penalty=penalty,
        entries_count=len(result.best_state.sessions),
        runtime_s=elapsed,
    )


@router.post("/reschedule/{timetable_id}", response_model=RescheduleResponse)
async def reschedule_endpoint(
    timetable_id: int,
    request: DisruptionRequest,
    db: DB,
    _: AdminUser,
):
    await db.get(Timetable, timetable_id)  # existence check
    ctx = await load_context(
        db, (await db.get(Timetable, timetable_id)).academic_term_id
    )

    from app.algorithms.greedy_constructor import load_context as _lc
    # Re-load context properly since we need academic_term_id
    tt = await db.get(Timetable, timetable_id)
    ctx = await _lc(db, tt.academic_term_id)

    state, _ = await _load_state_from_timetable(db, timetable_id)

    disruption = Disruption(
        teacher_unavailable={tuple(p) for p in request.teacher_unavailable},
        room_closed=set(request.room_closed),
    )

    t0 = time.time()
    result = run_reschedule(ctx, state, disruption)
    elapsed = time.time() - t0

    # Replace the persisted entries with the repaired timetable
    await db.execute(
        TimetableEntry.__table__.delete().where(
            TimetableEntry.timetable_id == timetable_id
        )
    )
    for session in result.new_state.sessions.values():
        for slot_id in session.slot_ids:
            db.add(TimetableEntry(
                timetable_id=timetable_id,
                course_offering_id=session.offering_id,
                room_id=session.room_id,
                time_slot_id=slot_id,
                session_type=session.session_type.value,
            ))
    tt.hard_violations = 0
    tt.soft_penalty = float(result.penalty_after)
    await db.commit()

    return RescheduleResponse(
        timetable_id=timetable_id,
        removed=len(result.removed),
        repaired=len(result.repaired),
        failed=len(result.failed),
        penalty_before=float(result.penalty_before),
        penalty_after=float(result.penalty_after),
        runtime_s=elapsed,
    )


@router.get("/timetables", response_model=list[TimetableSummary])
async def list_tt(db: DB, _: ReadOnlyUser):
    rows = await list_timetables(db)
    latest = await _latest_data_change(db)
    return [
        TimetableSummary(
            id=r.id, name=r.name, algorithm_name=r.algorithm_name,
            version=r.version, hard_violations=r.hard_violations,
            soft_penalty=r.soft_penalty, status=r.status,
            created_at=r.created_at.isoformat(),
            is_outdated=(latest is not None and r.created_at < latest),
        )
        for r in rows
    ]


@router.get("/timetables/{timetable_id}", response_model=TimetableGridResponse)
async def get_tt_grid(timetable_id: int, db: DB, _: ReadOnlyUser):
    grid = await get_grid(db, timetable_id)
    if grid is None:
        raise HTTPException(404, "Timetable not found")
    return grid
