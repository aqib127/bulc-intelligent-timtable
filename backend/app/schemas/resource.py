from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TeacherBase(BaseModel):
    department_id: int
    employee_code: str = Field(min_length=2, max_length=50)
    designation: str | None = Field(default=None, max_length=100)
    employment_type: str = Field(default="FULL_TIME", max_length=30)
    max_weekly_hours: int = Field(default=18, ge=1, le=40)


class TeacherCreate(TeacherBase):
    user_id: int


class TeacherUpdate(BaseModel):
    designation: str | None = None
    employment_type: str | None = None
    max_weekly_hours: int | None = Field(default=None, ge=1, le=40)
    is_active: bool | None = None


class TeacherResponse(TeacherBase):
    id: int
    user_id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class StudentBase(BaseModel):
    section_id: int
    enrollment_number: str = Field(min_length=2, max_length=50)


class StudentCreate(StudentBase):
    user_id: int


class StudentResponse(StudentBase):
    id: int
    user_id: int
    model_config = ConfigDict(from_attributes=True)


class RoomBase(BaseModel):
    room_code: str = Field(min_length=2, max_length=50)
    building: str = Field(min_length=1, max_length=100)
    floor: int | None = None
    capacity: int = Field(ge=1, le=1000)
    room_type: str = Field(pattern="^(LECTURE_HALL|LABORATORY|MULTIPURPOSE)$")


class RoomCreate(RoomBase):
    pass


class RoomUpdate(BaseModel):
    building: str | None = None
    floor: int | None = None
    capacity: int | None = Field(default=None, ge=1, le=1000)
    room_type: str | None = Field(default=None, pattern="^(LECTURE_HALL|LABORATORY|MULTIPURPOSE)$")
    is_active: bool | None = None


class RoomResponse(RoomBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class UserSummary(BaseModel):
    id: int
    full_name: str
    email: str | None
    role: str
    model_config = ConfigDict(from_attributes=True)