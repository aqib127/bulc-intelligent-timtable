"""Self-service endpoints: teacher/student fetch their own timetable."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_user
from app.db.session import get_db
from app.models.academic import AcademicTerm
from app.models.resources import Student, Teacher, User, UserRole
from app.models.scheduling import Timetable
from app.schemas.scheduling_run import TimetableGridResponse
from app.services.timetable_service import get_grid

router = APIRouter(prefix="/me", tags=["Self-Service"])
DB = Annotated[AsyncSession, Depends(get_db)]


async def _latest_timetable(db: AsyncSession) -> Timetable | None:
    term = (await db.execute(
        select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
    )).scalar_one_or_none()
    if term is None:
        return None
    return (await db.execute(
        select(Timetable)
        .where(Timetable.academic_term_id == term.id)
        .order_by(Timetable.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()


@router.get("/timetable", response_model=TimetableGridResponse)
async def my_timetable(
    current_user: Annotated[User, Depends(get_current_user)],
    db: DB,
):
    """Return the current user's timetable, filtered by role."""

    if current_user.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admins should use /scheduling/timetables/{id}.",
        )

    tt = await _latest_timetable(db)
    if tt is None:
        raise HTTPException(404, "No timetable has been generated yet.")

    if current_user.role == UserRole.TEACHER:
        teacher = (await db.execute(
            select(Teacher).where(Teacher.user_id == current_user.id)
        )).scalar_one_or_none()
        if teacher is None:
            raise HTTPException(404, "Teacher profile not found.")
        grid = await get_grid(db, tt.id, teacher_id=teacher.id)

    elif current_user.role == UserRole.STUDENT:
        student = (await db.execute(
            select(Student).where(Student.user_id == current_user.id)
        )).scalar_one_or_none()
        if student is None:
            raise HTTPException(404, "Student profile not found.")
        grid = await get_grid(db, tt.id, section_id=student.section_id)

    else:
        raise HTTPException(403, "Unsupported role.")

    if grid is None:
        raise HTTPException(404, "Timetable not found.")
    return grid