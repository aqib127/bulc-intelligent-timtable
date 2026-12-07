"""Independent verification of a completed timetable."""

from __future__ import annotations

from app.algorithms.domain import SchedulingContext, TimetableState
from app.algorithms.hard_constraints import (
    ConstraintCode,
    ConstraintViolation,
    check_contact_hours,
    first_violation,
)


def validate(state: TimetableState, ctx: SchedulingContext) -> list[ConstraintViolation]:
    violations: list[ConstraintViolation] = []
    for sid in list(state.sessions.keys()):
        session = state.remove(sid)
        if session is None:
            continue
        v = first_violation(session, ctx, state)
        if v is not None:
            violations.append(v)
        state.add(session)
    violations.extend(check_contact_hours(ctx, state))
    for tid, teacher in ctx.teachers.items():
        hours = state.teacher_weekly_hours(tid)
        if hours > teacher.max_weekly_hours:
            violations.append(ConstraintViolation(
                ConstraintCode.H10,
                f"teacher {tid} has {hours}h (max {teacher.max_weekly_hours})",
            ))
    return violations
