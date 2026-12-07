"""Greedy feasible constructor + DB context loader."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.algorithms.domain import (
    Availability,
    Room,
    ScheduledSession,
    SchedulingContext,
    Section,
    SessionType,
    SessionUnit,
    Slot,
    Teacher,
    TimetableState,
    WeekDay,
)
from app.algorithms.hard_constraints import first_violation
from app.models.academic import Course, Section as SectionModel
from app.models.resources import Room as RoomModel, RoomType, Teacher as TeacherModel
from app.models.scheduling import CourseOffering, TeacherAvailability, TimeSlot


async def load_context(db: AsyncSession, academic_term_id: int) -> SchedulingContext:
    teachers = {
        t.id: Teacher(t.id, t.department_id, t.max_weekly_hours)
        for t in (await db.execute(select(TeacherModel))).scalars().all()
    }
    rooms = {
        r.id: Room(r.id, r.room_code, r.capacity,
                   r.room_type == RoomType.LABORATORY, r.building)
        for r in (await db.execute(select(RoomModel))).scalars().all()
    }
    slots = {
        s.id: Slot(s.id, WeekDay(s.day.value), s.slot_number, s.is_break,
                   s.start_time, s.end_time)
        for s in (await db.execute(select(TimeSlot))).scalars().all()
    }
    sections = {
        s.id: Section(s.id, s.program_id, s.student_strength)
        for s in (await db.execute(
            select(SectionModel).where(SectionModel.academic_term_id == academic_term_id)
        )).scalars().all()
    }
    availability = {
        (a.teacher_id, a.time_slot_id): Availability(a.status.value)
        for a in (await db.execute(select(TeacherAvailability))).scalars().all()
    }
    courses = {c.id: c for c in (await db.execute(select(Course))).scalars().all()}
    offerings = (await db.execute(
        select(CourseOffering).where(
            CourseOffering.academic_term_id == academic_term_id,
            CourseOffering.is_active.is_(True),
        )
    )).scalars().all()

    units: list[SessionUnit] = []
    for o in offerings:
        course = courses.get(o.course_id)
        if course is None:
            continue
        if course.course_type in ("LECTURE", "MIXED") and o.required_lecture_hours > 0:
            for k in range(o.required_lecture_hours):
                units.append(SessionUnit(
                    session_id=o.id * 100 + k, offering_id=o.id,
                    course_id=course.id, section_id=o.section_id,
                    teacher_id=o.teacher_id,
                    session_type=SessionType.LECTURE, duration=1, priority=1,
                ))
        if course.course_type in ("LAB", "MIXED") and o.required_lab_hours > 0:
            units.append(SessionUnit(
                session_id=o.id * 100 + 50, offering_id=o.id,
                course_id=course.id, section_id=o.section_id,
                teacher_id=o.teacher_id,
                session_type=SessionType.LAB,
                duration=o.required_lab_hours, priority=10,
            ))

    return SchedulingContext(
        teachers=teachers, rooms=rooms, slots=slots, sections=sections,
        units=tuple(units), availability=availability,
        friday_prayer_slot_ids=frozenset(),
    )


def _lab_blocks(ctx: SchedulingContext, duration: int) -> list[tuple[int, ...]]:
    """All slot-number-contiguous blocks of `duration` slots per day.

    Returned in preference order: wall-clock-contiguous blocks first
    (gaps==0), then blocks that cross the lunch gap (gaps>0). H8 permits
    both; this ordering is what makes the greedy prefer the nicer ones
    when they are still free.
    """
    by_day: dict[WeekDay, list[Slot]] = {}
    for slot in ctx.slots.values():
        if slot.is_break:
            continue
        by_day.setdefault(slot.day, []).append(slot)

    scored: list[tuple[int, int, tuple[int, ...]]] = []
    for slots in by_day.values():
        slots.sort(key=lambda s: s.slot_number)
        for i in range(len(slots) - duration + 1):
            window = slots[i : i + duration]
            nums = [s.slot_number for s in window]
            if nums != list(range(nums[0], nums[0] + duration)):
                continue
            gaps = 0
            for a, b in zip(window, window[1:]):
                if a.end_time and b.start_time and a.end_time != b.start_time:
                    gaps += 1
            scored.append((gaps, nums[0], tuple(s.id for s in window)))

    scored.sort()
    return [b for _, _, b in scored]


def _avail_count(ctx: SchedulingContext, tid) -> int:
    if tid is None:
        return 999
    return sum(
        1 for (t, _s), st in ctx.availability.items()
        if t == tid and st != Availability.UNAVAILABLE
    )


def construct(ctx: SchedulingContext) -> tuple[TimetableState, list[SessionUnit]]:
    state = TimetableState()
    offering_days: dict[int, set[WeekDay]] = {}
    unplaced: list[SessionUnit] = []
    ordered = sorted(
        ctx.units,
        key=lambda u: (-u.priority, _avail_count(ctx, u.teacher_id), -u.duration),
    )
    last_by_day = {}
    for slot in ctx.slots.values():
        last_by_day[slot.day] = max(last_by_day.get(slot.day, 0), slot.slot_number)

    for unit in ordered:
        if unit.session_type == SessionType.LAB:
            blocks = _lab_blocks(ctx, unit.duration)
        else:
            blocks = [(sid,) for sid in ctx.slots.keys()]

        def block_score(b):
            first = ctx.slots[b[0]]
            repeat = 1 if first.day in offering_days.get(unit.offering_id, set()) else 0
            # Prefer blocks with zero wall-clock gaps (real-contiguous first,
            # then fall back to slot-number-contiguous blocks across lunch).
            gaps = 0
            for a, n in zip(b, b[1:]):
                sa, sn = ctx.slots[a], ctx.slots[n]
                if sa.end_time and sn.start_time and sa.end_time != sn.start_time:
                    gaps += 1
            last = 1 if len(b) == 1 and first.slot_number == last_by_day.get(first.day) else 0
            return (repeat, gaps, last, first.slot_number)

        blocks.sort(key=block_score)
        is_lab = unit.session_type == SessionType.LAB
        rooms = sorted(
            (r for r in ctx.rooms.values() if r.is_lab == is_lab),
            key=lambda r: r.capacity,
        )

        placed = False
        for block in blocks:
            for room in rooms:
                cand = ScheduledSession(
                    session_id=unit.session_id, offering_id=unit.offering_id,
                    course_id=unit.course_id, section_id=unit.section_id,
                    teacher_id=unit.teacher_id, session_type=unit.session_type,
                    room_id=room.id, slot_ids=block,
                )
                if first_violation(cand, ctx, state) is None:
                    state.add(cand)
                    offering_days.setdefault(unit.offering_id, set()).add(
                        ctx.slots[block[0]].day
                    )
                    placed = True
                    break
            if placed:
                break
        if not placed:
            unplaced.append(unit)
    return state, unplaced
