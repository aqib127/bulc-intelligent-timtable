"""Ten hard constraints (H1-H10) as pure predicates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.algorithms.domain import (
    Availability,
    SchedulingContext,
    ScheduledSession,
    SessionType,
    TimetableState,
)


class ConstraintCode(str):
    H1 = "H1_teacher_clash"
    H2 = "H2_room_clash"
    H3 = "H3_section_clash"
    H4 = "H4_room_capacity"
    H5 = "H5_room_type"
    H6 = "H6_teacher_availability"
    H7 = "H7_contact_hours"
    H8 = "H8_lab_consecutive"
    H9 = "H9_friday_prayer"
    H10 = "H10_max_weekly_hours"


@dataclass(frozen=True)
class ConstraintViolation:
    code: str
    message: str
    session_id: Optional[int] = None


def check_teacher_clash(candidate, _ctx, state) -> Optional[ConstraintViolation]:
    if candidate.teacher_id is None:
        return None
    for sid in candidate.slot_ids:
        if state.teacher_busy(candidate.teacher_id, sid):
            return ConstraintViolation(
                ConstraintCode.H1,
                f"teacher {candidate.teacher_id} busy at slot {sid}",
                candidate.session_id,
            )
    return None


def check_room_clash(candidate, _ctx, state) -> Optional[ConstraintViolation]:
    for sid in candidate.slot_ids:
        if state.room_busy(candidate.room_id, sid):
            return ConstraintViolation(
                ConstraintCode.H2,
                f"room {candidate.room_id} booked at slot {sid}",
                candidate.session_id,
            )
    return None


def check_section_clash(candidate, _ctx, state) -> Optional[ConstraintViolation]:
    for sid in candidate.slot_ids:
        if state.section_busy(candidate.section_id, sid):
            return ConstraintViolation(
                ConstraintCode.H3,
                f"section {candidate.section_id} busy at slot {sid}",
                candidate.session_id,
            )
    return None


def check_room_capacity(candidate, ctx, _state) -> Optional[ConstraintViolation]:
    room = ctx.rooms[candidate.room_id]
    section = ctx.sections[candidate.section_id]
    if room.capacity < section.student_strength:
        return ConstraintViolation(
            ConstraintCode.H4,
            f"room {room.room_code} cap {room.capacity} < section {section.student_strength}",
            candidate.session_id,
        )
    return None


def check_room_type(candidate, ctx, _state) -> Optional[ConstraintViolation]:
    room = ctx.rooms[candidate.room_id]
    if candidate.session_type == SessionType.LAB and not room.is_lab:
        return ConstraintViolation(
            ConstraintCode.H5,
            f"lab session in non-lab {room.room_code}",
            candidate.session_id,
        )
    if candidate.session_type == SessionType.LECTURE and room.is_lab:
        return ConstraintViolation(
            ConstraintCode.H5,
            f"lecture in laboratory {room.room_code}",
            candidate.session_id,
        )
    return None


def check_teacher_availability(candidate, ctx, _state) -> Optional[ConstraintViolation]:
    if candidate.teacher_id is None:
        return None
    for sid in candidate.slot_ids:
        status = ctx.availability.get((candidate.teacher_id, sid))
        if status == Availability.UNAVAILABLE:
            return ConstraintViolation(
                ConstraintCode.H6,
                f"teacher {candidate.teacher_id} unavailable at slot {sid}",
                candidate.session_id,
            )
    return None


def check_contact_hours(ctx, state) -> list[ConstraintViolation]:
    violations: list[ConstraintViolation] = []
    for offering_id, units in ctx.lectures_per_offering().items():
        required = sum(u.duration for u in units)
        scheduled = sum(
            len(s.slot_ids)
            for s in state.sessions.values()
            if s.offering_id == offering_id and s.session_type == SessionType.LECTURE
        )
        if scheduled != required:
            violations.append(ConstraintViolation(
                ConstraintCode.H7,
                f"offering {offering_id} lectures: {scheduled}/{required}",
            ))
    for offering_id, units in ctx.labs_per_offering().items():
        required = sum(u.duration for u in units)
        scheduled = sum(
            len(s.slot_ids)
            for s in state.sessions.values()
            if s.offering_id == offering_id and s.session_type == SessionType.LAB
        )
        if scheduled != required:
            violations.append(ConstraintViolation(
                ConstraintCode.H7,
                f"offering {offering_id} labs: {scheduled}/{required}",
            ))
    return violations


def check_lab_consecutive(candidate, ctx, _state) -> Optional[ConstraintViolation]:
    if candidate.session_type != SessionType.LAB:
        return None
    if len(candidate.slot_ids) != 3:
        return ConstraintViolation(
            ConstraintCode.H8,
            f"lab block must be 3 slots, got {len(candidate.slot_ids)}",
            candidate.session_id,
        )
    slots = [ctx.slots[sid] for sid in candidate.slot_ids]
    day = slots[0].day
    for s in slots:
        if s.day != day:
            return ConstraintViolation(
                ConstraintCode.H8, "lab block spans days", candidate.session_id,
            )
        if s.is_break:
            return ConstraintViolation(
                ConstraintCode.H8, "lab block crosses break", candidate.session_id,
            )
    numbers = sorted(s.slot_number for s in slots)
    if numbers != [numbers[0], numbers[0] + 1, numbers[0] + 2]:
        return ConstraintViolation(
            ConstraintCode.H8,
            f"lab block not consecutive by number: {numbers}",
            candidate.session_id,
        )
    return None


def check_friday_prayer(candidate, ctx, _state) -> Optional[ConstraintViolation]:
    for sid in candidate.slot_ids:
        if sid in ctx.friday_prayer_slot_ids:
            return ConstraintViolation(
                ConstraintCode.H9, f"slot {sid} inside Friday prayer", candidate.session_id,
            )
    return None


def check_max_weekly_hours(candidate, ctx, state) -> Optional[ConstraintViolation]:
    if candidate.teacher_id is None:
        return None
    teacher = ctx.teachers[candidate.teacher_id]
    projected = state.teacher_weekly_hours(candidate.teacher_id) + len(candidate.slot_ids)
    if projected > teacher.max_weekly_hours:
        return ConstraintViolation(
            ConstraintCode.H10,
            f"teacher {candidate.teacher_id} → {projected}h (max {teacher.max_weekly_hours})",
            candidate.session_id,
        )
    return None


PER_CANDIDATE_CHECKS = (
    check_teacher_clash,
    check_room_clash,
    check_section_clash,
    check_room_capacity,
    check_room_type,
    check_teacher_availability,
    check_lab_consecutive,
    check_friday_prayer,
    check_max_weekly_hours,
)


def first_violation(candidate, ctx, state) -> Optional[ConstraintViolation]:
    for fn in PER_CANDIDATE_CHECKS:
        v = fn(candidate, ctx, state)
        if v is not None:
            return v
    return None


def all_violations(candidate, ctx, state) -> list[ConstraintViolation]:
    out: list[ConstraintViolation] = []
    for fn in PER_CANDIDATE_CHECKS:
        v = fn(candidate, ctx, state)
        if v is not None:
            out.append(v)
    return out
