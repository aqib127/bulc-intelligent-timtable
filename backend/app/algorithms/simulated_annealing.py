"""Simulated Annealing for timetable scheduling."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from app.algorithms.domain import (
    ScheduledSession, SchedulingContext, SessionType, TimetableState,
)
from app.algorithms.greedy_constructor import _lab_blocks
from app.algorithms.hard_constraints import first_violation
from app.algorithms.soft_constraints import score


@dataclass
class SARun:
    best_penalty: int
    best_state: TimetableState
    history: list[int]
    iterations_run: int
    initial_penalty: int


def _to_scheduled(unit, room_id, slot_ids):
    return ScheduledSession(
        session_id=unit.session_id, offering_id=unit.offering_id,
        course_id=unit.course_id, section_id=unit.section_id,
        teacher_id=unit.teacher_id, session_type=unit.session_type,
        room_id=room_id, slot_ids=slot_ids,
    )


def _move_relocate(state, ctx, units):
    sid = random.choice(list(state.sessions.keys()))
    session = state.sessions[sid]
    unit = units[sid]
    is_lab = session.session_type == SessionType.LAB
    blocks = _lab_blocks(ctx, unit.duration) if is_lab else [(s,) for s in ctx.slots]
    rooms = [r for r in ctx.rooms.values() if r.is_lab == is_lab]
    for _ in range(20):
        room = random.choice(rooms)
        block = random.choice(blocks)
        if room.id == session.room_id and block == session.slot_ids:
            continue
        new_state = state.clone()
        new_state.remove(sid)
        cand = _to_scheduled(unit, room.id, block)
        if first_violation(cand, ctx, new_state) is None:
            new_state.add(cand)
            return new_state
    return None


def _move_swap(state, ctx, units):
    if len(state.sessions) < 2:
        return None
    ids = random.sample(list(state.sessions.keys()), 2)
    a, b = state.sessions[ids[0]], state.sessions[ids[1]]
    if a.session_type != b.session_type:
        return None
    new_state = state.clone()
    new_state.remove(a.session_id)
    new_state.remove(b.session_id)
    na = _to_scheduled(units[a.session_id], b.room_id, b.slot_ids)
    nb = _to_scheduled(units[b.session_id], a.room_id, a.slot_ids)
    if first_violation(na, ctx, new_state) is not None:
        return None
    new_state.add(na)
    if first_violation(nb, ctx, new_state) is not None:
        return None
    new_state.add(nb)
    return new_state


def _move_change_room(state, ctx, units):
    sid = random.choice(list(state.sessions.keys()))
    session = state.sessions[sid]
    unit = units[sid]
    rooms = [
        r for r in ctx.rooms.values()
        if r.is_lab == (session.session_type == SessionType.LAB)
        and r.id != session.room_id
    ]
    if not rooms:
        return None
    new_state = state.clone()
    new_state.remove(sid)
    cand = _to_scheduled(unit, random.choice(rooms).id, session.slot_ids)
    if first_violation(cand, ctx, new_state) is not None:
        return None
    new_state.add(cand)
    return new_state


def run_sa(
    ctx: SchedulingContext,
    initial_state: TimetableState,
    T0: float = 100.0,
    alpha: float = 0.995,
    iterations: int = 10000,
    T_end: float = 0.01,
    seed: int = 42,
    verbose: bool = False,
) -> SARun:
    random.seed(seed)
    units = {u.session_id: u for u in ctx.units}
    current = initial_state.clone()
    current_penalty = score(current, ctx)["weighted"]
    initial_penalty = current_penalty
    best = current.clone()
    best_penalty = current_penalty
    history = [initial_penalty]

    T = T0
    operators = [_move_relocate, _move_swap, _move_change_room]

    for it in range(1, iterations + 1):
        neighbour = random.choice(operators)(current, ctx, units)
        if neighbour is not None:
            p = score(neighbour, ctx)["weighted"]
            delta = p - current_penalty
            if delta <= 0 or random.random() < math.exp(-delta / max(T, 1e-9)):
                current = neighbour
                current_penalty = p
                if p < best_penalty:
                    best = current.clone()
                    best_penalty = p
        T = max(T_end, T * alpha)
        history.append(best_penalty)
        if verbose and it % 1000 == 0:
            print(f"    it {it:5d}  T={T:.3f}  best = {best_penalty}")

    return SARun(
        best_penalty=best_penalty,
        best_state=best,
        history=history,
        iterations_run=iterations,
        initial_penalty=initial_penalty,
    )
