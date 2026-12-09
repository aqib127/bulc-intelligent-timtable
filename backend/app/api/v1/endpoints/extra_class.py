"""Extra class scheduler: suggest and schedule supplementary sessions.

The suggest endpoint evaluates every (day, slot, room) combination
considering enrolled students' existing classes, the teacher's
availability, and room suitability. Returns candidates ranked by
how many students can attend, then by room capacity fit.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.db.session import get_db
from app.models.academic import Course, Section
from app.models.resources import Room, RoomType, Student, Teacher, User, UserRole
from app.models.scheduling import (
    AvailabilityStatus,
    CourseOffering,
    ExtraClass,
    Notification,
    NotificationType,
    TeacherAvailability,
    TimetableEntry,
    TimeSlot,
)

router = APIRouter(prefix="/extra-class", tags=["Extra Class"])
DB = Annotated[AsyncSession, Depends(get_db)]


# ---- Schemas ---------------------------------------------------------------


class SuggestRequest(BaseModel):
    offering_id: int


class Candidate(BaseModel):
    time_slot_id: int
    room_id: int
    day: str
    slot_number: int
    start_time: str
    end_time: str
    room_code: str
    student_attendance: int
    student_total: int
    attendance_pct: float
    teacher_available: bool
    room_ok: bool


class SuggestResponse(BaseModel):
    offering_id: int
    course_code: str
    course_title: str
    section_name: str
    teacher_name: str
    student_total: int
    candidates: list[Candidate]


class ScheduleRequest(BaseModel):
    offering_id: int
    time_slot_id: int
    room_id: int
    notes: str | None = Field(default=None, max_length=500)


class ExtraClassRow(BaseModel):
    id: int
    offering_id: int
    course_code: str
    course_title: str
    section_name: str
    teacher_name: str
    day: str
    slot_number: int
    start_time: str
    end_time: str
    room_code: str
    notes: str | None
    scheduled_at: str


# ---- Helpers ---------------------------------------------------------------


async def _resolve_teacher_scope(
    current_user: User, db: AsyncSession,
) -> Teacher | None:
    """Teacher role → their Teacher row. Admin → None (unrestricted)."""
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(403, "Students cannot schedule extra classes.")
    if current_user.role == UserRole.TEACHER:
        t = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if t is None:
            raise HTTPException(404, "Teacher profile not found.")
        return t
    return None


async def _offering_context(db: AsyncSession, offering_id: int):
    """Load offering + course + section + teacher, or 404."""
    offering = await db.get(CourseOffering, offering_id)
    if offering is None:
        raise HTTPException(404, "Course offering not found.")
    course = await db.get(Course, offering.course_id)
    section = await db.get(Section, offering.section_id)
    teacher = await db.get(Teacher, offering.teacher_id) if offering.teacher_id else None
    teacher_user = await db.get(User, teacher.user_id) if teacher else None
    return offering, course, section, teacher, teacher_user


# ---- Suggest ---------------------------------------------------------------


@router.post("/suggest", response_model=SuggestResponse)
async def suggest_slots(
    payload: SuggestRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    scope = await _resolve_teacher_scope(current_user, db)
    offering, course, section, teacher, teacher_user = await _offering_context(
        db, payload.offering_id,
    )

    if scope is not None and teacher is not None and teacher.id != scope.id:
        raise HTTPException(403, "You can only schedule extra classes for your own courses.")

    if course is None or section is None or teacher is None:
        raise HTTPException(400, "Offering is missing course, section, or teacher.")

    # Enrolled students
    students = (await db.execute(
        select(Student).where(Student.section_id == section.id)
    )).scalars().all()
    if not students:
        raise HTTPException(400, "No enrolled students for this section.")

    # Students' existing timetables — one active timetable lookup
    from app.models.scheduling import Timetable
    active_tt = (await db.execute(
        select(Timetable).order_by(Timetable.created_at.desc()).limit(1)
    )).scalar_one_or_none()

    student_busy: dict[tuple[int, int], set[int]] = {}  # (day_slot_id, slot_id) → user_ids
    # Simplify: map (slot_id) → set of user_ids that are busy in that slot
    # (we ignore cancelled entries — they're "free" for the student now)
    from app.models.scheduling import ClassCancellation
    cancelled_entry_ids = set(
        (await db.execute(select(ClassCancellation.timetable_entry_id))).scalars().all()
    )
    if active_tt is not None:
        rows = (await db.execute(
            select(TimetableEntry, CourseOffering)
            .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
            .where(TimetableEntry.timetable_id == active_tt.id)
        )).all()
        for entry, o in rows:
            if entry.id in cancelled_entry_ids:
                continue
            # which students does this entry affect? those in o.section_id
            for s in students:
                if s.section_id == o.section_id:
                    student_busy.setdefault(entry.time_slot_id, set()).add(s.user_id)

    # Teacher availability map
    avail_rows = (await db.execute(
        select(TeacherAvailability).where(TeacherAvailability.teacher_id == teacher.id)
    )).scalars().all()
    teacher_avail = {
        a.time_slot_id: a.status for a in avail_rows
    }

    # Teacher's own busy slots (their other classes in this timetable)
    teacher_busy_slots: set[int] = set()
    if active_tt is not None:
        t_rows = (await db.execute(
            select(TimetableEntry.time_slot_id)
            .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
            .where(
                TimetableEntry.timetable_id == active_tt.id,
                CourseOffering.teacher_id == teacher.id,
            )
        )).scalars().all()
        teacher_busy_slots = set(t_rows)

    # Room bookings across the active timetable + existing extra classes
    room_busy: dict[int, set[int]] = {}  # room_id → set of slot_ids
    if active_tt is not None:
        r_rows = (await db.execute(
            select(TimetableEntry.room_id, TimetableEntry.time_slot_id)
            .where(TimetableEntry.timetable_id == active_tt.id)
        )).all()
        for rid, sid in r_rows:
            room_busy.setdefault(rid, set()).add(sid)

    ex_rows = (await db.execute(
        select(ExtraClass.room_id, ExtraClass.time_slot_id)
    )).all()
    for rid, sid in ex_rows:
        room_busy.setdefault(rid, set()).add(sid)

    # Candidate rooms: any active room fitting capacity + suitable type
    rooms = (await db.execute(select(Room).where(Room.is_active.is_(True)))).scalars().all()
    is_lab_course = course.course_type == "LAB"
    eligible_rooms = [
        r for r in rooms
        if r.capacity >= section.student_strength
        and ((is_lab_course and r.room_type == RoomType.LABORATORY)
             or (not is_lab_course and r.room_type != RoomType.LABORATORY))
    ]

    all_slots = (await db.execute(select(TimeSlot).where(TimeSlot.is_break.is_(False)))).scalars().all()

    candidates: list[Candidate] = []
    student_ids = {s.user_id for s in students}
    total_students = len(student_ids)

    for slot in all_slots:
        # teacher must not be busy and must not be UNAVAILABLE
        status = teacher_avail.get(slot.id, AvailabilityStatus.AVAILABLE)
        teacher_ok = (slot.id not in teacher_busy_slots
                      and status != AvailabilityStatus.UNAVAILABLE)
        if not teacher_ok:
            continue

        # students busy in this slot
        busy_ids = student_busy.get(slot.id, set())
        attendance = total_students - len(busy_ids & student_ids)

        # find at least one free room
        for room in eligible_rooms:
            if slot.id in room_busy.get(room.id, set()):
                continue
            candidates.append(Candidate(
                time_slot_id=slot.id,
                room_id=room.id,
                day=slot.day.value,
                slot_number=slot.slot_number,
                start_time=slot.start_time.strftime("%H:%M"),
                end_time=slot.end_time.strftime("%H:%M"),
                room_code=room.room_code,
                student_attendance=attendance,
                student_total=total_students,
                attendance_pct=round(100.0 * attendance / total_students, 1),
                teacher_available=teacher_ok,
                room_ok=True,
            ))

    # Rank: attendance_pct desc, then earlier slot, then smaller room
    candidates.sort(key=lambda c: (-c.attendance_pct, c.slot_number, c.room_code))
    top = candidates[:15]

    return SuggestResponse(
        offering_id=offering.id,
        course_code=course.code,
        course_title=course.title,
        section_name=section.name,
        teacher_name=teacher_user.full_name if teacher_user else "—",
        student_total=total_students,
        candidates=top,
    )


# ---- Schedule --------------------------------------------------------------


@router.post("/schedule", response_model=ExtraClassRow)
async def schedule_extra(
    payload: ScheduleRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    scope = await _resolve_teacher_scope(current_user, db)
    offering, course, section, teacher, teacher_user = await _offering_context(
        db, payload.offering_id,
    )
    if scope is not None and teacher is not None and teacher.id != scope.id:
        raise HTTPException(403, "You can only schedule extra classes for your own courses.")

    slot = await db.get(TimeSlot, payload.time_slot_id)
    room = await db.get(Room, payload.room_id)
    if slot is None or room is None:
        raise HTTPException(404, "Time slot or room not found.")

    # Re-check no clash
    conflict_tt = (await db.execute(
        select(TimetableEntry).where(
            TimetableEntry.room_id == room.id,
            TimetableEntry.time_slot_id == slot.id,
        )
    )).scalars().first()
    if conflict_tt is not None:
        raise HTTPException(409, "Room is occupied at this slot in the base timetable.")

    conflict_extra = (await db.execute(
        select(ExtraClass).where(
            ExtraClass.room_id == room.id,
            ExtraClass.time_slot_id == slot.id,
        )
    )).scalars().first()
    if conflict_extra is not None:
        raise HTTPException(409, "Room is already used for another extra class at this slot.")

    ec = ExtraClass(
        course_offering_id=offering.id,
        room_id=room.id,
        time_slot_id=slot.id,
        scheduled_by_user_id=current_user.id,
        notes=payload.notes,
    )
    db.add(ec)
    await db.flush()

    # Notify enrolled students + the teacher
    students = (await db.execute(
        select(Student).where(Student.section_id == offering.section_id)
    )).scalars().all()
    body = (
        f"{course.code if course else '?'} ({course.title if course else '?'}) — "
        f"extra class scheduled on {slot.day.value.title()} slot {slot.slot_number} "
        f"({slot.start_time.strftime('%H:%M')}–{slot.end_time.strftime('%H:%M')}) "
        f"in room {room.room_code}."
    )
    recipients = {s.user_id for s in students}
    if teacher is not None:
        recipients.add(teacher.user_id)

    for uid in recipients:
        db.add(Notification(
            user_id=uid,
            type=NotificationType.EXTRA_CLASS,
            title=f"Extra class: {course.code if course else '?'}",
            body=body,
            related_entity=f"extra_classes:{ec.id}",
        ))

    await db.commit()
    await db.refresh(ec)

    return ExtraClassRow(
        id=ec.id,
        offering_id=offering.id,
        course_code=course.code if course else "—",
        course_title=course.title if course else "—",
        section_name=section.name if section else "—",
        teacher_name=teacher_user.full_name if teacher_user else "—",
        day=slot.day.value,
        slot_number=slot.slot_number,
        start_time=slot.start_time.strftime("%H:%M"),
        end_time=slot.end_time.strftime("%H:%M"),
        room_code=room.room_code,
        notes=ec.notes,
        scheduled_at=ec.created_at.isoformat(),
    )


# ---- List ------------------------------------------------------------------


@router.get("/me", response_model=list[ExtraClassRow])
async def my_extra_classes(
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    stmt = (
        select(ExtraClass, CourseOffering, Course, Section, TimeSlot, Room, Teacher, User)
        .join(CourseOffering, CourseOffering.id == ExtraClass.course_offering_id)
        .join(Course, Course.id == CourseOffering.course_id)
        .join(Section, Section.id == CourseOffering.section_id)
        .join(TimeSlot, TimeSlot.id == ExtraClass.time_slot_id)
        .join(Room, Room.id == ExtraClass.room_id)
        .outerjoin(Teacher, Teacher.id == CourseOffering.teacher_id)
        .outerjoin(User, User.id == Teacher.user_id)
    )
    if current_user.role == UserRole.STUDENT:
        student = (await db.execute(
            select(Student).where(Student.user_id == current_user.id)
        )).scalar_one_or_none()
        if student is None:
            return []
        stmt = stmt.where(CourseOffering.section_id == student.section_id)
    elif current_user.role == UserRole.TEACHER:
        teacher = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if teacher is None:
            return []
        stmt = stmt.where(CourseOffering.teacher_id == teacher.id)

    rows = (await db.execute(
        stmt.order_by(ExtraClass.created_at.desc())
    )).all()

    return [
        ExtraClassRow(
            id=ec.id,
            offering_id=off.id,
            course_code=course.code,
            course_title=course.title,
            section_name=section.name,
            teacher_name=teacher_user.full_name if teacher_user else "—",
            day=slot.day.value,
            slot_number=slot.slot_number,
            start_time=slot.start_time.strftime("%H:%M"),
            end_time=slot.end_time.strftime("%H:%M"),
            room_code=room.room_code,
            notes=ec.notes,
            scheduled_at=ec.created_at.isoformat(),
        )
        for ec, off, course, section, slot, room, teacher, teacher_user in rows
    ]


# ---- Offers for teacher dropdown -------------------------------------------


@router.get("/my-offerings")
async def my_offerings(
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    """Offerings the current user can schedule extra classes for."""
    stmt = (
        select(CourseOffering, Course, Section, Teacher, User)
        .join(Course, Course.id == CourseOffering.course_id)
        .join(Section, Section.id == CourseOffering.section_id)
        .outerjoin(Teacher, Teacher.id == CourseOffering.teacher_id)
        .outerjoin(User, User.id == Teacher.user_id)
    )
    if current_user.role == UserRole.TEACHER:
        teacher = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if teacher is None:
            return []
        stmt = stmt.where(CourseOffering.teacher_id == teacher.id)

    rows = (await db.execute(
        stmt.where(CourseOffering.is_active.is_(True))
    )).all()
    return [
        {
            "id": off.id,
            "course_code": course.code,
            "course_title": course.title,
            "section_name": section.name,
            "teacher_name": teacher_user.full_name if teacher_user else "—",
        }
        for off, course, section, teacher, teacher_user in rows
    ]