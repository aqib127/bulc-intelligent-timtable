"""Extra class scheduler: suggest and schedule supplementary sessions."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import require_roles
from app.db.session import get_db
from app.models.academic import Course, Section
from app.models.resources import Room, RoomType, Student, Teacher, User, UserRole
from app.models.scheduling import (
    AvailabilityStatus,
    ClassCancellation,
    CourseOffering,
    ExtraClass,
    Notification,
    NotificationType,
    TeacherAvailability,
    Timetable,
    TimetableEntry,
    TimeSlot,
)

router = APIRouter(prefix="/extra-class", tags=["Extra Class"])
DB = Annotated[AsyncSession, Depends(get_db)]

# A dependency that validates the role BEFORE the request body is parsed.
# This makes bad-body requests return 403 (RBAC) rather than 422 (validation)
# for users who aren't allowed to touch the endpoint at all.
AdminOrTeacher = Annotated[
    User, Depends(require_roles("ADMIN", "TEACHER")),
]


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


async def _verify_offering_ownership(
    db: AsyncSession, offering_id: int, current_user: User,
) -> Teacher:
    """Confirm the user owns this offering (teacher) or is admin.

    Returns the Teacher owning the offering when the caller is a TEACHER
    (used for further filtering). Raises 404/403 otherwise.
    """
    offering = await db.get(CourseOffering, offering_id)
    if offering is None:
        raise HTTPException(404, "Course offering not found.")
    if current_user.role == UserRole.ADMIN:
        teacher = await db.get(Teacher, offering.teacher_id) if offering.teacher_id else None
        if teacher is None:
            raise HTTPException(400, "Offering has no teacher assigned.")
        return teacher
    # current_user is TEACHER (guaranteed by dependency)
    teacher = (await db.execute(
        select(Teacher).where(Teacher.user_id == current_user.id)
    )).scalar_one_or_none()
    if teacher is None:
        raise HTTPException(404, "Teacher profile not found.")
    if offering.teacher_id != teacher.id:
        raise HTTPException(403, "You can only schedule extra classes for your own courses.")
    return teacher


@router.post("/suggest", response_model=SuggestResponse)
async def suggest_slots(
    payload: SuggestRequest,
    current_user: AdminOrTeacher,
    db: DB,
):
    """Suggest the best (slot, room) combinations for an extra class.

    Evaluates every non-break slot against:
      - teacher availability (must not be UNAVAILABLE)
      - teacher's existing classes (must not clash)
      - enrolled students' existing classes (any clash = attendance loss)
      - room capacity, type, and existing bookings
    Ranks candidates by student attendance % first, then by slot number.
    """
    teacher = await _verify_offering_ownership(db, payload.offering_id, current_user)

    offering = await db.get(CourseOffering, payload.offering_id)
    course = await db.get(Course, offering.course_id)
    section = await db.get(Section, offering.section_id)
    teacher_user = await db.get(User, teacher.user_id)
    if course is None or section is None:
        raise HTTPException(400, "Offering is missing course or section.")

    students = (await db.execute(
        select(Student).where(Student.section_id == section.id)
    )).scalars().all()
    if not students:
        raise HTTPException(400, "No enrolled students for this section.")

    active_tt = (await db.execute(
        select(Timetable).order_by(Timetable.created_at.desc()).limit(1)
    )).scalar_one_or_none()

    cancelled_entry_ids = set(
        (await db.execute(select(ClassCancellation.timetable_entry_id))).scalars().all()
    )

    student_busy: dict[int, set[int]] = {}
    if active_tt is not None:
        rows = (await db.execute(
            select(TimetableEntry, CourseOffering)
            .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
            .where(TimetableEntry.timetable_id == active_tt.id)
        )).all()
        for entry, o in rows:
            if entry.id in cancelled_entry_ids:
                continue
            for s in students:
                if s.section_id == o.section_id:
                    student_busy.setdefault(entry.time_slot_id, set()).add(s.user_id)

    avail_rows = (await db.execute(
        select(TeacherAvailability).where(TeacherAvailability.teacher_id == teacher.id)
    )).scalars().all()
    teacher_avail = {a.time_slot_id: a.status for a in avail_rows}

    teacher_busy_slots: set[int] = set()
    if active_tt is not None:
        t_slots = (await db.execute(
            select(TimetableEntry.time_slot_id)
            .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
            .where(
                TimetableEntry.timetable_id == active_tt.id,
                CourseOffering.teacher_id == teacher.id,
            )
        )).scalars().all()
        teacher_busy_slots = set(t_slots)

    room_busy: dict[int, set[int]] = {}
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

    rooms = (await db.execute(select(Room).where(Room.is_active.is_(True)))).scalars().all()
    is_lab_course = course.course_type == "LAB"
    eligible_rooms = [
        r for r in rooms
        if r.capacity >= section.student_strength
        and ((is_lab_course and r.room_type == RoomType.LABORATORY)
             or (not is_lab_course and r.room_type != RoomType.LABORATORY))
    ]

    all_slots = (await db.execute(
        select(TimeSlot).where(TimeSlot.is_break.is_(False))
    )).scalars().all()

    student_ids = {s.user_id for s in students}
    total_students = len(student_ids)
    candidates: list[Candidate] = []

    for slot in all_slots:
        status = teacher_avail.get(slot.id, AvailabilityStatus.AVAILABLE)
        if slot.id in teacher_busy_slots or status == AvailabilityStatus.UNAVAILABLE:
            continue
        busy_ids = student_busy.get(slot.id, set())
        attendance = total_students - len(busy_ids & student_ids)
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
                teacher_available=True,
                room_ok=True,
            ))

    candidates.sort(key=lambda c: (-c.attendance_pct, c.slot_number, c.room_code))

    return SuggestResponse(
        offering_id=offering.id,
        course_code=course.code,
        course_title=course.title,
        section_name=section.name,
        teacher_name=teacher_user.full_name if teacher_user else "—",
        student_total=total_students,
        candidates=candidates[:15],
    )


@router.post("/schedule", response_model=ExtraClassRow)
async def schedule_extra(
    payload: ScheduleRequest,
    current_user: AdminOrTeacher,
    db: DB,
):
    teacher = await _verify_offering_ownership(db, payload.offering_id, current_user)
    offering = await db.get(CourseOffering, payload.offering_id)
    course = await db.get(Course, offering.course_id)
    section = await db.get(Section, offering.section_id)
    teacher_user = await db.get(User, teacher.user_id)

    slot = await db.get(TimeSlot, payload.time_slot_id)
    room = await db.get(Room, payload.room_id)
    if slot is None or room is None:
        raise HTTPException(404, "Time slot or room not found.")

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
    # Include the actor so their own bell reflects the action they just took
    recipients.add(current_user.id)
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


@router.get("/me", response_model=list[ExtraClassRow])
async def my_extra_classes(
    current_user: Annotated[User, Depends(require_roles("ADMIN", "TEACHER", "STUDENT"))],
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

    rows = (await db.execute(stmt.order_by(ExtraClass.created_at.desc()))).all()
    return [
        ExtraClassRow(
            id=ec.id, offering_id=off.id,
            course_code=course.code, course_title=course.title,
            section_name=section.name,
            teacher_name=teacher_user.full_name if teacher_user else "—",
            day=slot.day.value, slot_number=slot.slot_number,
            start_time=slot.start_time.strftime("%H:%M"),
            end_time=slot.end_time.strftime("%H:%M"),
            room_code=room.room_code, notes=ec.notes,
            scheduled_at=ec.created_at.isoformat(),
        )
        for ec, off, course, section, slot, room, teacher, teacher_user in rows
    ]


@router.get("/my-offerings")
async def my_offerings(
    current_user: AdminOrTeacher,
    db: DB,
):
    """Offerings the current user can schedule extra classes for.

    Admin: all active offerings.
    Teacher: only offerings assigned to them.
    Student: 403 — role is verified by the AdminOrTeacher dependency.
    """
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