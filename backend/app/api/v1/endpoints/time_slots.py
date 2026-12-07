from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.scheduling import TimeSlot
from app.schemas.scheduling import TimeSlotCreate, TimeSlotResponse

router = APIRouter(prefix="/time-slots", tags=["Time Slots"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[TimeSlotResponse])
async def list_slots(db: DB, _: ReadOnlyUser):
    result = await db.execute(
        select(TimeSlot).order_by(TimeSlot.slot_number)
    )
    return result.scalars().all()


@router.post("", response_model=TimeSlotResponse, status_code=201)
async def create_slot(payload: TimeSlotCreate, db: DB, _: AdminUser):
    slot = TimeSlot(**payload.model_dump())
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot