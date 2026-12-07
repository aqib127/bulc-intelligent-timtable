from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.academic import AcademicTerm
from app.schemas.academic import (
    AcademicTermCreate,
    AcademicTermResponse,
    AcademicTermUpdate,
)

router = APIRouter(prefix="/academic-terms", tags=["Academic Terms"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[AcademicTermResponse])
async def list_terms(db: DB, _: ReadOnlyUser):
    result = await db.execute(
        select(AcademicTerm).order_by(AcademicTerm.academic_year.desc())
    )
    return result.scalars().all()


@router.post(
    "",
    response_model=AcademicTermResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_term(payload: AcademicTermCreate, db: DB, _: AdminUser):
    term = AcademicTerm(**payload.model_dump())
    db.add(term)
    await db.commit()
    await db.refresh(term)
    return term


@router.get("/{term_id}", response_model=AcademicTermResponse)
async def get_term(term_id: int, db: DB, _: ReadOnlyUser):
    term = await db.get(AcademicTerm, term_id)
    if not term:
        raise HTTPException(404, "Academic term not found")
    return term


@router.patch("/{term_id}", response_model=AcademicTermResponse)
async def update_term(
    term_id: int,
    payload: AcademicTermUpdate,
    db: DB,
    _: AdminUser,
):
    term = await db.get(AcademicTerm, term_id)
    if not term:
        raise HTTPException(404, "Academic term not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(term, field, value)
    await db.commit()
    await db.refresh(term)
    return term