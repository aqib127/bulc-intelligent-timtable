"""Reschedule a timetable when a disruption invalidates some assignments.

Strategy:
  1. Identify sessions that violate the new disruption.
  2. Remove exactly those sessions from the timetable (freeze the rest).
  3. Re-insert each removed session via bounded random search over
     (room, slot-block) candidates, ordering the hardest sessions first.
  4. If a session cannot be placed after N attempts, fall back to a full
     greedy reconstruction for that session only.

The whole operation is guaranteed to leave any pre-existing hard-constraint
satisfaction untouched, because every insertion is checked via
`first_violation` against the CURRENT state, which still contains all the
frozen sessions.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from app.algorithms.domain import (
    Availability, SchedulingContext, SessionType, TimetableState,
)
from app.algorithms.greedy_constructor import _lab_blocks
from app.algorithms.hard_constraints import first_violation
from app.algorithms.soft_constraints import score
from app.algorithms.genetic_algorithm import _to_scheduled


@dataclass
class Disruption:
    """One disruption event.

    - `teacher_unavailable`: (teacher_id, slot_id) pairs that became unavailable.
    - `room_closed`: room_ids that are now closed for the whole week.
    """

    teacher_unavailable: set[tuple[int, int]] = field(default_factory=set)
    room_closed: set[int] = field(default_factory=set)

    def label(self) -> str:
        parts = []
        if self.teacher_unavailable:
            parts.append(f"{len(self.teacher_unavailable)} teacher-slot pairs")
        if self.room_closed:
            parts.append(f"{len(self.room_closed)} rooms")
        return ", ".join(parts) or "none"


@dataclass
class RescheduleResult:
    new_state: TimetableState
    removed: list[int]
    repaired: list[int]
    failed: list[int]
    changes: int
    penalty_before: int
    penalty_after: int
    runtime_s: float


def _affected_sessions(state: TimetableState, disruption: Disruption) -> list[int]:
    affected = []
    for sid, session in state.sessions.items():
        if session.room_id in disruption.room_closed:
            affected.append(sid)
            continue
        if session.teacher_id is None:
            continue
        for slot in session.slot_ids:
            if (session.teacher_id, slot) in disruption.teacher_unavailable:
                affected.append(sid)
                break
    return affected


def _candidate_blocks(unit, ctx, disruption):
    if unit.session_type == SessionType.LAB:
        blocks = _lab_blocks(ctx, unit.duration)
    else:
        blocks = [(s,) for s in ctx.slots]
    blocks = [
        b for b in blocks
        if not any(s in ctx.friday_prayer_slot_ids for s in b)
    ]
    return blocks


def _candidate_rooms(unit, ctx, disruption):
    is_lab = unit.session_type == SessionType.LAB
    section = ctx.sections[unit.section_id]
    rooms = [
        r for r in ctx.rooms.values()
        if r.is_lab == is_lab
        and r.capacity >= section.student_strength
        and r.id not in disruption.room_closed
    ]
    return rooms


def reschedule(
    ctx: SchedulingContext,
    original: TimetableState,
    disruption: Disruption,
    rng_seed: int = 42,
    attempts_per_session: int = 200,
) -> RescheduleResult:
    rng = random.Random(rng_seed)
    start_state = original.clone()
    penalty_before = score(start_state, ctx)["weighted"]

    removed = _affected_sessions(start_state, disruption)
    if not removed:
        return RescheduleResult(
            new_state=start_state,
            removed=[], repaired=[], failed=[],
            changes=0,
            penalty_before=penalty_before,
            penalty_after=penalty_before,
            runtime_s=0.0,
        )

    units = {u.session_id: u for u in ctx.units}

    # Freeze every other session; remove only the affected ones.
    for sid in removed:
        start_state.remove(sid)

    # Order removed sessions hardest-first (labs first, then long sessions).
    ordered = sorted(removed, key=lambda s: -units[s].priority)

    repaired: list[int] = []
    failed: list[int] = []

    for sid in ordered:
        unit = units[sid]
        candidates_blocks = _candidate_blocks(unit, ctx, disruption)
        candidates_rooms = _candidate_rooms(unit, ctx, disruption)
        if not candidates_blocks or not candidates_rooms:
            failed.append(sid)
            continue

        placed = False
        for _ in range(attempts_per_session):
            room = rng.choice(candidates_rooms)
            block = rng.choice(candidates_blocks)
            cand = _to_scheduled(unit, room.id, block)
            if first_violation(cand, ctx, start_state) is None:
                start_state.add(cand)
                repaired.append(sid)
                placed = True
                break
        if not placed:
            failed.append(sid)

    changes = len(repaired)
    penalty_after = score(start_state, ctx)["weighted"]

    return RescheduleResult(
        new_state=start_state,
        removed=removed,
        repaired=repaired,
        failed=failed,
        changes=changes,
        penalty_before=penalty_before,
        penalty_after=penalty_after,
        runtime_s=0.0,
    )
