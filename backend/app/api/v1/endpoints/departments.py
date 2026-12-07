from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import Department
from app.schemas.academic import (
    DepartmentCreate, DepartmentResponse, DepartmentUpdate,
)

router = APIRouter(prefix="/departments", tags=["Departments"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[DepartmentResponse])
async def list_departments(db: DB, _: ReadOnlyUser):
    result = await db.execute(select(Department).order_by(Department.name))
    return result.scalars().all()


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
async def create_department(payload: DepartmentCreate, db: DB, _: AdminUser):
    dup = await db.execute(
        select(Department).where(
            (Department.name == payload.name) | (Department.code == payload.code)
        )
    )
    if dup.scalar_one_or_none():
        raise HTTPException(409, "Department name or code already exists")

    dept = Department(**payload.model_dump())
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return dept


@router.get("/{dept_id}", response_model=DepartmentResponse)
async def get_department(dept_id: int, db: DB, _: ReadOnlyUser):
    dept = await db.get(Department, dept_id)
    if not dept:
        raise HTTPException(404, "Department not found")
    return dept


@router.patch("/{dept_id}", response_model=DepartmentResponse)
async def update_department(
    dept_id: int, payload: DepartmentUpdate, db: DB, _: AdminUser,
):
    dept = await db.get(Department, dept_id)
    if not dept:
        raise HTTPException(404, "Department not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(dept, field, value)
    await db.commit()
    await db.refresh(dept)
    return dept


@router.delete("/{dept_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_department(dept_id: int, db: DB, _: AdminUser):
    dept = await db.get(Department, dept_id)
    if not dept:
        raise HTTPException(404, "Department not found")
    dept.is_active = False
    await db.commit()