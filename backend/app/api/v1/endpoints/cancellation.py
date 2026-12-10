"""Class cancellation + notification endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.api.deps import AdminUser
from app.db.session import get_db
from app.models.academic import Course, Section
from app.models.resources import Student, Teacher, User, UserRole
from app.models.scheduling import (
    CancellationScope,
    ClassCancellation,
    CourseOffering,
    Notification,
    NotificationType,
    TimetableEntry,
    TimeSlot,
)

router = APIRouter(prefix="/cancellations", tags=["Cancellations"])
DB = Annotated[AsyncSession, Depends(get_db)]


class CancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    scope: str = Field(default="THIS_WEEK", pattern="^(THIS_WEEK|PERMANENT)$")


class CancelResponse(BaseModel):
    id: int
    timetable_entry_id: int
    cancelled_by_user_id: int
    reason: str | None
    scope: str
    notified_students: int


class CancellationRow(BaseModel):
    id: int
    timetable_entry_id: int
    course_code: str
    course_title: str
    section_name: str
    day: str
    slot_number: int
    start_time: str
    end_time: str
    reason: str | None
    scope: str
    cancelled_at: str


@router.post("/entry/{timetable_entry_id}", response_model=CancelResponse)
async def cancel_entry(
    timetable_entry_id: int,
    payload: CancelRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    """Cancel one scheduled class session.

    ADMIN: any entry. TEACHER: own offerings only. STUDENT: 403.
    """
    if current_user.role == UserRole.STUDENT:
        raise HTTPException(403, "Students cannot cancel classes.")

    entry = await db.get(TimetableEntry, timetable_entry_id)
    if entry is None:
        raise HTTPException(404, "Timetable entry not found.")

    offering = await db.get(CourseOffering, entry.course_offering_id)
    if offering is None:
        raise HTTPException(404, "Course offering missing.")

    if current_user.role == UserRole.TEACHER:
        teacher = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if teacher is None or offering.teacher_id != teacher.id:
            raise HTTPException(403, "You can only cancel your own classes.")

    existing = (await db.execute(
        select(ClassCancellation).where(
            ClassCancellation.timetable_entry_id == entry.id,
            ClassCancellation.cancelled_for_date.is_(None),
        )
    )).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(409, "This class is already cancelled.")

    cancellation = ClassCancellation(
        timetable_entry_id=entry.id,
        cancelled_by_user_id=current_user.id,
        reason=payload.reason,
        scope=CancellationScope(payload.scope),
        cancelled_for_date=None,
    )
    db.add(cancellation)
    await db.flush()

    course = await db.get(Course, offering.course_id)
    slot = await db.get(TimeSlot, entry.time_slot_id)
    body = (
        f"{course.code if course else '?'} "
        f"({course.title if course else '?'}) "
        f"on {slot.day.value.title()} slot {slot.slot_number} "
        f"({slot.start_time.strftime('%H:%M')}–{slot.end_time.strftime('%H:%M')}) "
        f"has been cancelled."
    )

    recipients: set[int] = set()
    students = (await db.execute(
        select(Student).where(Student.section_id == offering.section_id)
    )).scalars().all()
    for s in students:
        recipients.add(s.user_id)
    if offering.teacher_id:
        teacher = await db.get(Teacher, offering.teacher_id)
        if teacher:
            recipients.add(teacher.user_id)

    # Include the actor so their own bell reflects the action they just took
    recipients.add(current_user.id)

    for uid in recipients:
        db.add(Notification(
            user_id=uid,
            type=NotificationType.CLASS_CANCELLED,
            title=f"Class cancelled: {course.code if course else '?'}",
            body=body,
            related_entity=f"class_cancellations:{cancellation.id}",
        ))

    await db.commit()
    await db.refresh(cancellation)

    return CancelResponse(
        id=cancellation.id,
        timetable_entry_id=cancellation.timetable_entry_id,
        cancelled_by_user_id=cancellation.cancelled_by_user_id,
        reason=cancellation.reason,
        scope=cancellation.scope.value,
        notified_students=len(students),
    )


@router.get("/entry/{timetable_entry_id}")
async def is_entry_cancelled(
    timetable_entry_id: int,
    db: DB,
    _: Annotated[User, Depends(get_current_user)],
):
    row = (await db.execute(
        select(ClassCancellation).where(
            ClassCancellation.timetable_entry_id == timetable_entry_id,
            ClassCancellation.cancelled_for_date.is_(None),
        )
    )).scalar_one_or_none()
    if row is None:
        return {"cancelled": False}
    return {
        "cancelled": True,
        "id": row.id,
        "reason": row.reason,
        "scope": row.scope.value,
        "cancelled_by_user_id": row.cancelled_by_user_id,
    }


@router.get("/timetable/{timetable_id}", response_model=list[CancellationRow])
async def timetable_cancellations(
    timetable_id: int,
    db: DB,
    _: AdminUser,
):
    """All cancellations for one timetable (admin only)."""
    rows = (await db.execute(
        select(ClassCancellation, TimetableEntry, CourseOffering, Course, Section, TimeSlot)
        .join(TimetableEntry, TimetableEntry.id == ClassCancellation.timetable_entry_id)
        .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
        .join(Course, Course.id == CourseOffering.course_id)
        .join(Section, Section.id == CourseOffering.section_id)
        .join(TimeSlot, TimeSlot.id == TimetableEntry.time_slot_id)
        .where(TimetableEntry.timetable_id == timetable_id)
        .order_by(ClassCancellation.created_at.desc())
    )).all()

    return [
        CancellationRow(
            id=c.id,
            timetable_entry_id=c.timetable_entry_id,
            course_code=course.code,
            course_title=course.title,
            section_name=section.name,
            day=slot.day.value,
            slot_number=slot.slot_number,
            start_time=slot.start_time.strftime("%H:%M"),
            end_time=slot.end_time.strftime("%H:%M"),
            reason=c.reason,
            scope=c.scope.value,
            cancelled_at=c.created_at.isoformat(),
        )
        for c, entry, offering, course, section, slot in rows
    ]


@router.get("/me", response_model=list[CancellationRow])
async def my_cancellations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    stmt = (
        select(ClassCancellation, TimetableEntry, CourseOffering, Course, Section, TimeSlot)
        .join(TimetableEntry, TimetableEntry.id == ClassCancellation.timetable_entry_id)
        .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
        .join(Course, Course.id == CourseOffering.course_id)
        .join(Section, Section.id == CourseOffering.section_id)
        .join(TimeSlot, TimeSlot.id == TimetableEntry.time_slot_id)
    )

    if current_user.role == UserRole.TEACHER:
        teacher = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if teacher is None:
            return []
        stmt = stmt.where(CourseOffering.teacher_id == teacher.id)
    elif current_user.role == UserRole.STUDENT:
        student = (await db.execute(
            select(Student).where(Student.user_id == current_user.id)
        )).scalar_one_or_none()
        if student is None:
            return []
        stmt = stmt.where(CourseOffering.section_id == student.section_id)

    rows = (await db.execute(
        stmt.order_by(ClassCancellation.created_at.desc())
    )).all()

    return [
        CancellationRow(
            id=c.id,
            timetable_entry_id=c.timetable_entry_id,
            course_code=course.code,
            course_title=course.title,
            section_name=section.name,
            day=slot.day.value,
            slot_number=slot.slot_number,
            start_time=slot.start_time.strftime("%H:%M"),
            end_time=slot.end_time.strftime("%H:%M"),
            reason=c.reason,
            scope=c.scope.value,
            cancelled_at=c.created_at.isoformat(),
        )
        for c, entry, offering, course, section, slot in rows
    ]


# ---- Notifications ---------------------------------------------------------


class NotificationRow(BaseModel):
    id: int
    type: str
    title: str
    body: str | None
    is_read: bool
    created_at: str


@router.get("/notifications/me", response_model=list[NotificationRow])
async def my_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    rows = (await db.execute(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    )).scalars().all()
    return [
        NotificationRow(
            id=n.id,
            type=n.type.value,
            title=n.title,
            body=n.body,
            is_read=n.is_read,
            created_at=n.created_at.isoformat(),
        )
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
async def mark_read(
    notification_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    n = await db.get(Notification, notification_id)
    if n is None or n.user_id != current_user.id:
        raise HTTPException(404, "Notification not found.")
    n.is_read = True
    await db.commit()
    return {"ok": True}