from pydantic import BaseModel, ConfigDict, Field


class DepartmentBase(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=20)
    description: str | None = Field(default=None, max_length=500)


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class DepartmentResponse(DepartmentBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class ProgramBase(BaseModel):
    department_id: int
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=30)
    degree_level: str = Field(default="Undergraduate", max_length=30)
    duration_semesters: int = Field(default=8, ge=1, le=20)


class ProgramCreate(ProgramBase):
    pass


class ProgramUpdate(BaseModel):
    name: str | None = None
    degree_level: str | None = None
    duration_semesters: int | None = Field(default=None, ge=1, le=20)
    is_active: bool | None = None


class ProgramResponse(ProgramBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class AcademicTermBase(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    academic_year: str = Field(min_length=4, max_length=20)
    semester_type: str = Field(min_length=2, max_length=30)
    start_date: str | None = None
    end_date: str | None = None
    is_active: bool = False


class AcademicTermCreate(AcademicTermBase):
    pass


class AcademicTermUpdate(BaseModel):
    name: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_active: bool | None = None


class AcademicTermResponse(AcademicTermBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CourseBase(BaseModel):
    department_id: int
    code: str = Field(min_length=2, max_length=30)
    title: str = Field(min_length=2, max_length=200)
    credit_hours: int = Field(ge=1, le=10)
    lecture_hours: int = Field(default=0, ge=0, le=10)
    lab_hours: int = Field(default=0, ge=0, le=10)
    course_type: str = Field(pattern="^(LECTURE|LAB|MIXED)$")


class CourseCreate(CourseBase):
    pass


class CourseUpdate(BaseModel):
    title: str | None = None
    credit_hours: int | None = Field(default=None, ge=1, le=10)
    lecture_hours: int | None = Field(default=None, ge=0, le=10)
    lab_hours: int | None = Field(default=None, ge=0, le=10)
    course_type: str | None = Field(default=None, pattern="^(LECTURE|LAB|MIXED)$")
    is_active: bool | None = None


class CourseResponse(CourseBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class SectionBase(BaseModel):
    program_id: int
    academic_term_id: int
    name: str = Field(min_length=1, max_length=50)
    batch_year: int = Field(ge=2000, le=2100)
    semester_number: int = Field(ge=1, le=12)
    student_strength: int = Field(ge=1, le=500)


class SectionCreate(SectionBase):
    pass


class SectionUpdate(BaseModel):
    name: str | None = None
    student_strength: int | None = Field(default=None, ge=1, le=500)
    is_active: bool | None = None


class SectionResponse(SectionBase):
    id: int
    is_active: bool
    model_config = ConfigDict(from_attributes=True)