"""Persistence helpers: save a TimetableState to Timetable/TimetableEntry,
and load it back for grid display.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.algorithms.domain import SchedulingContext, TimetableState
from app.models.academic import Course, Section
from app.models.resources import Room, Teacher, User
from app.models.scheduling import (
    CourseOffering, Timetable, TimetableEntry, TimeSlot,
)
from app.schemas.scheduling_run import GridEntry, TimetableGridResponse


async def save_timetable(
    db: AsyncSession,
    state: TimetableState,
    *,
    name: str,
    algorithm_name: str,
    academic_term_id: int,
    hard_violations: int = 0,
    soft_penalty: float = 0.0,
) -> Timetable:
    tt = Timetable(
        academic_term_id=academic_term_id,
        name=name,
        version=1,
        algorithm_name=algorithm_name,
        hard_violations=hard_violations,
        soft_penalty=soft_penalty,
        status="DRAFT",
    )
    db.add(tt)
    await db.flush()

    for session in state.sessions.values():
        for slot_id in session.slot_ids:
            db.add(TimetableEntry(
                timetable_id=tt.id,
                course_offering_id=session.offering_id,
                room_id=session.room_id,
                time_slot_id=slot_id,
                session_type=session.session_type.value,
            ))

    await db.commit()
    await db.refresh(tt)
    return tt


async def list_timetables(
    db: AsyncSession, term_id: int | None = None,
) -> list[Timetable]:
    stmt = select(Timetable).order_by(Timetable.created_at.desc())
    if term_id:
        stmt = stmt.where(Timetable.academic_term_id == term_id)
    return (await db.execute(stmt)).scalars().all()


async def get_grid(
    db: AsyncSession,
    timetable_id: int,
    *,
    teacher_id: int | None = None,
    section_id: int | None = None,
) -> TimetableGridResponse | None:
    tt = await db.get(Timetable, timetable_id)
    if tt is None:
        return None

    entries = (await db.execute(
        select(TimetableEntry).where(TimetableEntry.timetable_id == timetable_id)
    )).scalars().all()

    if not entries:
        return TimetableGridResponse(
            timetable_id=tt.id, name=tt.name,
            algorithm=tt.algorithm_name,
            hard_violations=tt.hard_violations,
            soft_penalty=tt.soft_penalty, entries=[],
        )

    offering_ids = {e.course_offering_id for e in entries}
    room_ids = {e.room_id for e in entries}
    slot_ids = {e.time_slot_id for e in entries}

    offerings = {
        o.id: o for o in (await db.execute(
            select(CourseOffering).where(CourseOffering.id.in_(offering_ids))
        )).scalars().all()
    }

    course_ids = {o.course_id for o in offerings.values()}
    section_ids = {o.section_id for o in offerings.values()}
    teacher_ids = {o.teacher_id for o in offerings.values() if o.teacher_id}

    courses = {
        c.id: c for c in (await db.execute(
            select(Course).where(Course.id.in_(course_ids))
        )).scalars().all()
    }
    sections = {
        s.id: s for s in (await db.execute(
            select(Section).where(Section.id.in_(section_ids))
        )).scalars().all()
    }
    teachers = {
        t.id: t for t in (await db.execute(
            select(Teacher).where(Teacher.id.in_(teacher_ids))
        )).scalars().all()
    }
    user_ids = {t.user_id for t in teachers.values()}
    users = {
        u.id: u for u in (await db.execute(
            select(User).where(User.id.in_(user_ids))
        )).scalars().all()
    } if user_ids else {}
    rooms = {
        r.id: r for r in (await db.execute(
            select(Room).where(Room.id.in_(room_ids))
        )).scalars().all()
    }
    slots = {
        s.id: s for s in (await db.execute(
            select(TimeSlot).where(TimeSlot.id.in_(slot_ids))
        )).scalars().all()
    }

    grid: list[GridEntry] = []
    for e in entries:
        o = offerings.get(e.course_offering_id)
        if o is None:
            continue
        if teacher_id is not None and o.teacher_id != teacher_id:
            continue
        if section_id is not None and o.section_id != section_id:
            continue
        c = courses.get(o.course_id)
        sec = sections.get(o.section_id)
        if c is None or sec is None:
            continue
        t = teachers.get(o.teacher_id) if o.teacher_id else None
        teacher_name = users[t.user_id].full_name if (t and t.user_id in users) else "—"
        room = rooms.get(e.room_id)
        slot = slots.get(e.time_slot_id)
        if room is None or slot is None:
            continue

        grid.append(GridEntry(
            offering_id=e.course_offering_id,
            day=slot.day.value,
            slot_number=slot.slot_number,
            start_time=slot.start_time.strftime("%H:%M"),
            end_time=slot.end_time.strftime("%H:%M"),
            course_code=c.code,
            course_title=c.title,
            session_type=e.session_type,
            section_name=sec.name,
            teacher_name=teacher_name,
            room_code=room.room_code,
        ))

    return TimetableGridResponse(
        timetable_id=tt.id, name=tt.name,
        algorithm=tt.algorithm_name,
        hard_violations=tt.hard_violations,
        soft_penalty=tt.soft_penalty,
        entries=grid,
    )