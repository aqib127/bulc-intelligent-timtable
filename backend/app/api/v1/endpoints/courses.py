from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import Course, Department
from app.schemas.academic import CourseCreate, CourseResponse, CourseUpdate

router = APIRouter(prefix="/courses", tags=["Courses"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[CourseResponse])
async def list_courses(
    db: DB, _: ReadOnlyUser,
    department_id: int | None = None,
    course_type: str | None = None,
):
    stmt = select(Course).order_by(Course.code)
    if department_id:
        stmt = stmt.where(Course.department_id == department_id)
    if course_type:
        stmt = stmt.where(Course.course_type == course_type)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
async def create_course(payload: CourseCreate, db: DB, _: AdminUser):
    if not await db.get(Department, payload.department_id):
        raise HTTPException(404, "Department not found")
    dup = await db.execute(
        select(Course).where(
            Course.department_id == payload.department_id,
            Course.code == payload.code,
        )
    )
    if dup.scalar_one_or_none():
        raise HTTPException(409, "Course code already exists in this department")
    course = Course(**payload.model_dump())
    db.add(course)
    await db.commit()
    await db.refresh(course)
    return course


@router.patch("/{course_id}", response_model=CourseResponse)
async def update_course(
    course_id: int, payload: CourseUpdate, db: DB, _: AdminUser,
):
    course = await db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(course, field, value)
    await db.commit()
    await db.refresh(course)
    return course