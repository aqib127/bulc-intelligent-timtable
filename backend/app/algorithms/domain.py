"""
Immutable domain model for the scheduling engine.
Mirrors the DB models but contains ONLY the fields the algorithm needs,
so GA/SA loops stay fast and unit-testable without touching Postgres.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from enum import Enum
from typing import Optional


class SessionType(str, Enum):
    LECTURE = "LECTURE"
    LAB = "LAB"


class WeekDay(str, Enum):
    MONDAY = "MONDAY"
    TUESDAY = "TUESDAY"
    WEDNESDAY = "WEDNESDAY"
    THURSDAY = "THURSDAY"
    FRIDAY = "FRIDAY"
    SATURDAY = "SATURDAY"


class Availability(str, Enum):
    AVAILABLE = "AVAILABLE"
    PREFERRED = "PREFERRED"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class Teacher:
    id: int
    department_id: int
    max_weekly_hours: int = 18


@dataclass(frozen=True, slots=True)
class Room:
    id: int
    room_code: str
    capacity: int
    is_lab: bool
    building: str = ""


@dataclass(frozen=True, slots=True)
class Slot:
    id: int
    day: WeekDay
    slot_number: int
    is_break: bool = False
    start_time: Optional[time] = None
    end_time: Optional[time] = None


@dataclass(frozen=True, slots=True)
class Section:
    id: int
    program_id: int
    student_strength: int


@dataclass(frozen=True, slots=True)
class SessionUnit:
    session_id: int
    offering_id: int
    course_id: int
    section_id: int
    teacher_id: Optional[int]
    session_type: SessionType
    duration: int = 1
    priority: int = 0


@dataclass(frozen=True, slots=True)
class ScheduledSession:
    session_id: int
    offering_id: int
    course_id: int
    section_id: int
    teacher_id: Optional[int]
    session_type: SessionType
    room_id: int
    slot_ids: tuple[int, ...]


@dataclass(frozen=True)
class SchedulingContext:
    teachers: dict
    rooms: dict
    slots: dict
    sections: dict
    units: tuple
    availability: dict
    friday_prayer_slot_ids: frozenset = frozenset()

    def lectures_per_offering(self) -> dict:
        out = {}
        for u in self.units:
            if u.session_type == SessionType.LECTURE:
                out.setdefault(u.offering_id, []).append(u)
        return out

    def labs_per_offering(self) -> dict:
        out = {}
        for u in self.units:
            if u.session_type == SessionType.LAB:
                out.setdefault(u.offering_id, []).append(u)
        return out


class TimetableState:
    __slots__ = ("sessions", "teacher_slot", "room_slot", "section_slot")

    def __init__(self) -> None:
        self.sessions: dict = {}
        self.teacher_slot: dict = {}
        self.room_slot: dict = {}
        self.section_slot: dict = {}

    def add(self, s: ScheduledSession) -> None:
        if s.session_id in self.sessions:
            raise ValueError(f"session {s.session_id} already scheduled")
        self.sessions[s.session_id] = s
        for sid in s.slot_ids:
            if s.teacher_id is not None:
                self.teacher_slot.setdefault((s.teacher_id, sid), []).append(s.session_id)
            self.room_slot.setdefault((s.room_id, sid), []).append(s.session_id)
            self.section_slot.setdefault((s.section_id, sid), []).append(s.session_id)

    def remove(self, session_id: int) -> Optional[ScheduledSession]:
        s = self.sessions.pop(session_id, None)
        if s is None:
            return None
        for sid in s.slot_ids:
            if s.teacher_id is not None:
                self._drop(self.teacher_slot, (s.teacher_id, sid), session_id)
            self._drop(self.room_slot, (s.room_id, sid), session_id)
            self._drop(self.section_slot, (s.section_id, sid), session_id)
        return s

    @staticmethod
    def _drop(index: dict, key: tuple, session_id: int) -> None:
        bucket = index.get(key)
        if not bucket:
            return
        if session_id in bucket:
            bucket.remove(session_id)
        if not bucket:
            del index[key]

    def teacher_busy(self, teacher_id: int, slot_id: int) -> bool:
        return bool(self.teacher_slot.get((teacher_id, slot_id)))

    def room_busy(self, room_id: int, slot_id: int) -> bool:
        return bool(self.room_slot.get((room_id, slot_id)))

    def section_busy(self, section_id: int, slot_id: int) -> bool:
        return bool(self.section_slot.get((section_id, slot_id)))

    def teacher_weekly_hours(self, teacher_id: int) -> int:
        return sum(
            len(s.slot_ids)
            for s in self.sessions.values()
            if s.teacher_id == teacher_id
        )

    def clone(self) -> "TimetableState":
        fresh = TimetableState()
        for s in self.sessions.values():
            fresh.add(s)
        return fresh
