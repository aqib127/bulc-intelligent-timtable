from pydantic import BaseModel, ConfigDict, Field


class GenerateRequest(BaseModel):
    academic_term_id: int
    algorithm: str = Field(default="SA", pattern="^(GA|SA)$")
    name: str | None = None
    seed: int = 42
    iterations: int = Field(default=5000, ge=100, le=100_000)
    generations: int = Field(default=50, ge=5, le=1_000)


class GenerateResponse(BaseModel):
    timetable_id: int
    name: str
    algorithm: str
    hard_violations: int
    soft_penalty: float
    entries_count: int
    runtime_s: float


class DisruptionRequest(BaseModel):
    teacher_unavailable: list[tuple[int, int]] = []
    room_closed: list[int] = []


class RescheduleResponse(BaseModel):
    timetable_id: int
    removed: int
    repaired: int
    failed: int
    penalty_before: float
    penalty_after: float
    runtime_s: float


class GridEntry(BaseModel):
    entry_id: int
    offering_id: int
    day: str
    slot_number: int
    start_time: str
    end_time: str
    course_code: str
    course_title: str
    session_type: str
    section_name: str
    teacher_name: str
    room_code: str


class TimetableGridResponse(BaseModel):
    timetable_id: int
    name: str
    algorithm: str | None
    hard_violations: int
    soft_penalty: float
    entries: list[GridEntry]


class TimetableSummary(BaseModel):
    id: int
    name: str
    algorithm_name: str | None
    version: int
    hard_violations: int
    soft_penalty: float
    status: str
    created_at: str
    is_outdated: bool = False
    model_config = ConfigDict(from_attributes=True)