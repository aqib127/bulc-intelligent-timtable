from datetime import time
from pydantic import BaseModel, ConfigDict, Field


class TimeSlotBase(BaseModel):
    day: str = Field(pattern="^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY)$")
    slot_number: int = Field(ge=1, le=20)
    start_time: time
    end_time: time
    is_break: bool = False
    break_name: str | None = Field(default=None, max_length=100)


class TimeSlotCreate(TimeSlotBase):
    pass


class TimeSlotResponse(TimeSlotBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CourseOfferingBase(BaseModel):
    course_id: int
    section_id: int
    academic_term_id: int
    teacher_id: int | None = None
    required_lecture_hours: int = Field(default=0, ge=0, le=10)
    required_lab_hours: int = Field(default=0, ge=0, le=10)


class CourseOfferingCreate(CourseOfferingBase):
    pass


class CourseOfferingUpdate(BaseModel):
    teacher_id: int | None = None
    required_lecture_hours: int | None = Field(default=None, ge=0, le=10)
    required_lab_hours: int | None = Field(default=None, ge=0, le=10)
    is_active: bool | None = None


class CourseOfferingResponse(CourseOfferingBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class TimetableEntryResponse(BaseModel):
    id: int
    course_offering_id: int
    room_id: int
    time_slot_id: int
    session_type: str
    model_config = ConfigDict(from_attributes=True)


class TimetableResponse(BaseModel):
    id: int
    academic_term_id: int
    name: str
    version: int
    algorithm_name: str | None
    hard_violations: int
    soft_penalty: float
    status: str
    entries: list[TimetableEntryResponse] = []
    model_config = ConfigDict(from_attributes=True)