from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import Department, Program
from app.schemas.academic import ProgramCreate, ProgramResponse, ProgramUpdate

router = APIRouter(prefix="/programs", tags=["Programs"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[ProgramResponse])
async def list_programs(
    db: DB, _: ReadOnlyUser, department_id: int | None = None,
):
    stmt = select(Program).order_by(Program.name)
    if department_id:
        stmt = stmt.where(Program.department_id == department_id)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("", response_model=ProgramResponse, status_code=status.HTTP_201_CREATED)
async def create_program(payload: ProgramCreate, db: DB, _: AdminUser):
    if not await db.get(Department, payload.department_id):
        raise HTTPException(404, "Department not found")
    if (await db.execute(select(Program).where(Program.code == payload.code))).scalar_one_or_none():
        raise HTTPException(409, "Program code already exists")
    program = Program(**payload.model_dump())
    db.add(program)
    await db.commit()
    await db.refresh(program)
    return program


@router.patch("/{program_id}", response_model=ProgramResponse)
async def update_program(
    program_id: int, payload: ProgramUpdate, db: DB, _: AdminUser,
):
    program = await db.get(Program, program_id)
    if not program:
        raise HTTPException(404, "Program not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(program, field, value)
    await db.commit()
    await db.refresh(program)
    return program