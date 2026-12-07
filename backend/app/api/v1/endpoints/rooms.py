from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AdminUser, ReadOnlyUser
from app.db.session import get_db
from app.models.resources import Room
from app.schemas.resource import RoomCreate, RoomResponse, RoomUpdate

router = APIRouter(prefix="/rooms", tags=["Rooms"])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=list[RoomResponse])
async def list_rooms(db: DB, _: ReadOnlyUser, room_type: str | None = None):
    stmt = select(Room).order_by(Room.room_code)
    if room_type:
        stmt = stmt.where(Room.room_type == room_type)
    return (await db.execute(stmt)).scalars().all()


@router.post("", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
async def create_room(payload: RoomCreate, db: DB, _: AdminUser):
    if (await db.execute(
        select(Room).where(Room.room_code == payload.room_code)
    )).scalar_one_or_none():
        raise HTTPException(409, "Room code already exists")
    room = Room(**payload.model_dump())
    db.add(room)
    await db.commit()
    await db.refresh(room)
    return room


@router.patch("/{room_id}", response_model=RoomResponse)
async def update_room(
    room_id: int, payload: RoomUpdate, db: DB, _: AdminUser,
):
    room = await db.get(Room, room_id)
    if not room:
        raise HTTPException(404, "Room not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(room, field, value)
    await db.commit()
    await db.refresh(room)
    return room