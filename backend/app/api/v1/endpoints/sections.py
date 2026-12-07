from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import AcademicTerm, Program, Section
from app.schemas.academic import SectionCreate, SectionResponse, SectionUpdate

router = APIRouter(prefix="/sections", tags=["Sections"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[SectionResponse])
async def list_sections(
    db: DB, _: ReadOnlyUser,
    program_id: int | None = None,
    academic_term_id: int | None = None,
):
    stmt = select(Section).order_by(Section.batch_year, Section.name)
    if program_id:
        stmt = stmt.where(Section.program_id == program_id)
    if academic_term_id:
        stmt = stmt.where(Section.academic_term_id == academic_term_id)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=SectionResponse, status_code=status.HTTP_201_CREATED)
async def create_section(payload: SectionCreate, db: DB, _: AdminUser):
    if not await db.get(Program, payload.program_id):
        raise HTTPException(404, "Program not found")
    if not await db.get(AcademicTerm, payload.academic_term_id):
        raise HTTPException(404, "Academic term not found")
    section = Section(**payload.model_dump())
    db.add(section)
    await db.commit()
    await db.refresh(section)
    return section


@router.patch("/{section_id}", response_model=SectionResponse)
async def update_section(
    section_id: int, payload: SectionUpdate, db: DB, _: AdminUser,
):
    section = await db.get(Section, section_id)
    if not section:
        raise HTTPException(404, "Section not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(section, field, value)
    await db.commit()
    await db.refresh(section)
    return section