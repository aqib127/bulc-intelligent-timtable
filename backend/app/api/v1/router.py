from fastapi import APIRouter

from app.api.v1.endpoints import (
    academic_terms, auth, course_offerings, courses, departments,
    me, programs, rooms, scheduling, sections, teachers, time_slots,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(departments.router)
api_router.include_router(programs.router)
api_router.include_router(academic_terms.router)
api_router.include_router(courses.router)
api_router.include_router(sections.router)
api_router.include_router(teachers.router)
api_router.include_router(rooms.router)
api_router.include_router(time_slots.router)
api_router.include_router(course_offerings.router)
api_router.include_router(scheduling.router)
