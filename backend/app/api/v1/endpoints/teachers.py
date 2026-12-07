from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import Department
from app.models.resources import Teacher
from app.schemas.resource import TeacherCreate, TeacherResponse, TeacherUpdate

router = APIRouter(prefix="/teachers", tags=["Teachers"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[TeacherResponse])
async def list_teachers(
    db: DB, _: ReadOnlyUser, department_id: int | None = None,
):
    stmt = select(Teacher).order_by(Teacher.employee_code)
    if department_id:
        stmt = stmt.where(Teacher.department_id == department_id)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=TeacherResponse, status_code=status.HTTP_201_CREATED)
async def create_teacher(payload: TeacherCreate, db: DB, _: AdminUser):
    if not await db.get(Department, payload.department_id):
        raise HTTPException(404, "Department not found")
    if (await db.execute(
        select(Teacher).where(Teacher.employee_code == payload.employee_code)
    )).scalar_one_or_none():
        raise HTTPException(409, "Employee code already exists")
    teacher = Teacher(**payload.model_dump())
    db.add(teacher)
    await db.commit()
    await db.refresh(teacher)
    return teacher


@router.patch("/{teacher_id}", response_model=TeacherResponse)
async def update_teacher(
    teacher_id: int, payload: TeacherUpdate, db: DB, _: AdminUser,
):
    teacher = await db.get(Teacher, teacher_id)
    if not teacher:
        raise HTTPException(404, "Teacher not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(teacher, field, value)
    await db.commit()
    await db.refresh(teacher)
    return teacher