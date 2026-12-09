"""Bulk import + query for teacher availability."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.resources import Teacher, User
from app.models.scheduling import (
    AvailabilityStatus,
    TeacherAvailability,
    TimeSlot,
)

router = APIRouter(prefix="/teacher-availability", tags=["Teacher Availability"])
DB = Annotated[AsyncSession, Depends(get_db)]


class AvailabilityEntry(BaseModel):
    teacher_email: str = Field(min_length=5)
    day: str = Field(pattern="^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY)$")
    slot_number: int = Field(ge=1, le=20)
    status: str = Field(pattern="^(AVAILABLE|UNAVAILABLE|PREFERRED)$")
    preference_weight: int = Field(default=0, ge=0, le=10)


class BulkImportRequest(BaseModel):
    replace_existing: bool = True
    entries: list[AvailabilityEntry] = Field(min_length=1)


class BulkImportResponse(BaseModel):
    processed: int
    upserted: int
    skipped_teacher: int
    skipped_slot: int


@router.post("/bulk-import", response_model=BulkImportResponse)
async def bulk_import_availability(
    payload: BulkImportRequest,
    db: DB,
    _: AdminUser,
):
    """Bulk import teacher availability from the admin UI.

    Each entry maps (teacher_email, day, slot_number) to a status.
    When replace_existing=True, all existing rows for the teachers in
    this batch are deleted first, so the import is idempotent.
    """

    teachers_by_email = {}
    for teacher, user in (await db.execute(
        select(Teacher, User).join(User, User.id == Teacher.user_id)
    )).all():
        if user.email:
            teachers_by_email[user.email.lower()] = teacher

    slots_by_key = {
        (s.day.value, s.slot_number): s
        for s in (await db.execute(select(TimeSlot))).scalars().all()
    }

    skipped_teacher = 0
    skipped_slot = 0
    valid: list[tuple[int, int, AvailabilityStatus, int]] = []

    for e in payload.entries:
        teacher = teachers_by_email.get(e.teacher_email.lower().strip())
        if teacher is None:
            skipped_teacher += 1
            continue
        slot = slots_by_key.get((e.day.upper(), e.slot_number))
        if slot is None:
            skipped_slot += 1
            continue
        valid.append((
            teacher.id, slot.id,
            AvailabilityStatus(e.status),
            e.preference_weight,
        ))

    if not valid:
        raise HTTPException(
            400,
            "No valid entries. Check that teacher emails exist and day/slot_number are correct.",
        )

    if payload.replace_existing:
        teacher_ids = {v[0] for v in valid}
        await db.execute(
            delete(TeacherAvailability).where(
                TeacherAvailability.teacher_id.in_(teacher_ids)
            )
        )

    for tid, sid, status, weight in valid:
        existing = (await db.execute(
            select(TeacherAvailability).where(
                TeacherAvailability.teacher_id == tid,
                TeacherAvailability.time_slot_id == sid,
            )
        )).scalar_one_or_none()
        if existing:
            existing.status = status
            existing.preference_weight = weight
        else:
            db.add(TeacherAvailability(
                teacher_id=tid,
                time_slot_id=sid,
                status=status,
                preference_weight=weight,
            ))

    await db.commit()

    return BulkImportResponse(
        processed=len(payload.entries),
        upserted=len(valid),
        skipped_teacher=skipped_teacher,
        skipped_slot=skipped_slot,
    )


@router.get("/{teacher_id}")
async def get_teacher_availability(
    teacher_id: int,
    db: DB,
    _: ReadOnlyUser,
):
    """Return one teacher's availability as flat rows."""

    rows = (await db.execute(
        select(TeacherAvailability, TimeSlot)
        .join(TimeSlot, TimeSlot.id == TeacherAvailability.time_slot_id)
        .where(TeacherAvailability.teacher_id == teacher_id)
    )).all()

    return [
        {
            "day": slot.day.value,
            "slot_number": slot.slot_number,
            "start_time": slot.start_time.strftime("%H:%M"),
            "end_time": slot.end_time.strftime("%H:%M"),
            "status": avail.status.value,
            "preference_weight": avail.preference_weight,
        }
        for avail, slot in rows
    ]
