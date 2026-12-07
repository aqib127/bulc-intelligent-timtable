from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import AcademicTerm, Course, Section
from app.models.resources import Teacher
from app.models.scheduling import CourseOffering
from app.schemas.scheduling import (
    CourseOfferingCreate, CourseOfferingResponse, CourseOfferingUpdate,
)

router = APIRouter(prefix="/course-offerings", tags=["Course Offerings"])
DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[CourseOfferingResponse])
async def list_offerings(
    db: DB, _: ReadOnlyUser,
    section_id: int | None = None,
    academic_term_id: int | None = None,
):
    stmt = select(CourseOffering)
    if section_id:
        stmt = stmt.where(CourseOffering.section_id == section_id)
    if academic_term_id:
        stmt = stmt.where(CourseOffering.academic_term_id == academic_term_id)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=CourseOfferingResponse, status_code=201)
async def create_offering(payload: CourseOfferingCreate, db: DB, _: AdminUser):
    for model, ident in [
        (Course, payload.course_id),
        (Section, payload.section_id),
        (AcademicTerm, payload.academic_term_id),
    ]:
        if not await db.get(model, ident):
            raise HTTPException(404, f"{model.__name__} not found")
    if payload.teacher_id and not await db.get(Teacher, payload.teacher_id):
        raise HTTPException(404, "Teacher not found")
    offering = CourseOffering(**payload.model_dump())
    db.add(offering)
    await db.commit()
    await db.refresh(offering)
    return offering


@router.patch("/{offering_id}", response_model=CourseOfferingResponse)
async def update_offering(
    offering_id: int, payload: CourseOfferingUpdate, db: DB, _: AdminUser,
):
    offering = await db.get(CourseOffering, offering_id)
    if not offering:
        raise HTTPException(404, "Offering not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(offering, field, value)
    await db.commit()
    await db.refresh(offering)
    return offering