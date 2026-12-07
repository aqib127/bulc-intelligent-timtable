"""Genetic Algorithm for timetable scheduling (position-based crossover)."""

from __future__ import annotations

import random
from dataclasses import dataclass

from app.algorithms.domain import (
    ScheduledSession, SchedulingContext, SessionType, TimetableState,
)
from app.algorithms.greedy_constructor import _lab_blocks
from app.algorithms.hard_constraints import first_violation
from app.algorithms.soft_constraints import score


Gene = tuple[int, int, tuple[int, ...]]


@dataclass
class GARun:
    best_penalty: int
    best_state: TimetableState
    history: list[int]
    generation_reached: int
    initial_penalty: int


def _to_scheduled(unit, room_id, slot_ids):
    return ScheduledSession(
        session_id=unit.session_id, offering_id=unit.offering_id,
        course_id=unit.course_id, section_id=unit.section_id,
        teacher_id=unit.teacher_id, session_type=unit.session_type,
        room_id=room_id, slot_ids=slot_ids,
    )


def _decode(genes, ctx, units):
    state = TimetableState()
    seen = set()
    for sid, room_id, slot_ids in genes:
        if sid in seen:
            return None      # duplicate gene = malformed chromosome
        seen.add(sid)
        unit = units.get(sid)
        if unit is None:
            return None
        cand = _to_scheduled(unit, room_id, slot_ids)
        if first_violation(cand, ctx, state) is not None:
            return None
        state.add(cand)
    return state


def _encode(state):
    return [(s.session_id, s.room_id, s.slot_ids) for s in state.sessions.values()]


def _random_position(unit, ctx):
    is_lab = unit.session_type == SessionType.LAB
    blocks = _lab_blocks(ctx, unit.duration) if is_lab else [(sid,) for sid in ctx.slots]
    rooms = [r for r in ctx.rooms.values() if r.is_lab == is_lab]
    return random.choice(rooms), random.choice(blocks)


# --- State-level neighbourhood operators (same as SA) ----------------------
def _op_relocate(state, ctx, units):
    sid = random.choice(list(state.sessions.keys()))
    session = state.sessions[sid]
    unit = units[sid]
    for _ in range(15):
        room, block = _random_position(unit, ctx)
        if room.id == session.room_id and block == session.slot_ids:
            continue
        st = state.clone()
        st.remove(sid)
        cand = _to_scheduled(unit, room.id, block)
        if first_violation(cand, ctx, st) is None:
            st.add(cand)
            return st
    return None


def _op_swap(state, ctx, units):
    if len(state.sessions) < 2:
        return None
    a_id, b_id = random.sample(list(state.sessions.keys()), 2)
    a, b = state.sessions[a_id], state.sessions[b_id]
    if a.session_type != b.session_type:
        return None
    st = state.clone()
    st.remove(a_id)
    st.remove(b_id)
    na = _to_scheduled(units[a_id], b.room_id, b.slot_ids)
    if first_violation(na, ctx, st) is not None:
        return None
    st.add(na)
    nb = _to_scheduled(units[b_id], a.room_id, a.slot_ids)
    if first_violation(nb, ctx, st) is not None:
        return None
    st.add(nb)
    return st


def _op_change_room(state, ctx, units):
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
    st = state.clone()
    st.remove(sid)
    cand = _to_scheduled(unit, random.choice(rooms).id, session.slot_ids)
    if first_violation(cand, ctx, st) is not None:
        return None
    st.add(cand)
    return st


OPERATORS = (_op_relocate, _op_swap, _op_change_room)


def _k_local(state, ctx, units, k=3):
    for _ in range(k):
        nb = random.choice(OPERATORS)(state, ctx, units)
        if nb is not None:
            state = nb
    return state


def run_ga(
    ctx: SchedulingContext,
    initial_state: TimetableState,
    population_size: int = 100,
    generations: int = 50,
    mutation_rate: float = 0.05,
    tournament_k: int = 3,
    seed: int = 42,
    verbose: bool = False,
) -> GARun:
    random.seed(seed)
    units = {u.session_id: u for u in ctx.units}
    initial_genes = _encode(initial_state)
    initial_penalty = score(initial_state, ctx)["weighted"]

    cache: dict = {}

    def evaluate(genes):
        key = tuple(sorted(genes))
        if key in cache:
            return cache[key]
        st = _decode(genes, ctx, units)
        if st is None:
            cache[key] = (None, None)
            return (None, None)
        p = score(st, ctx)["weighted"]
        cache[key] = (p, st)
        return (p, st)

    # ---- Initial population: greedy + K-local perturbations --------------
    population = [initial_genes]
    for _ in range(population_size - 1):
        st = initial_state.clone()
        st = _k_local(st, ctx, units, k=random.randint(2, 5))
        population.append(_encode(st))

    best_genes = initial_genes
    best_penalty = initial_penalty
    history = [initial_penalty]

    for gen in range(1, generations + 1):
        scored = []
        for genes in population:
            p, st = evaluate(genes)
            scored.append((p if p is not None else 10**9, genes))
            if p is not None and p < best_penalty:
                best_penalty = p
                best_genes = list(genes)

        def select():
            k = min(tournament_k, len(scored))
            return min(random.sample(scored, k), key=lambda x: x[0])[1]

        new_pop = [best_genes]
        while len(new_pop) < population_size:
            p1 = select()
            p2 = select()
            n = len(p1)

            # Position-based crossover: start from feasible p1, overwrite
            # up to n/4 random positions with p2's gene. Feasibility is
            # repaired by falling back to p1's state if the child is broken.
            # Position-based crossover with deduplication.
            # Walk both parents position-by-position. At positions chosen
            # for override, prefer p2's gene IF that session has not yet
            # been used. Otherwise take p1's gene at that position.
            child_genes = []
            used_ids: set = set()
            n_ovr = random.randint(0, max(1, n // 4))
            override_positions = set(random.sample(range(n), min(n_ovr, n)))

            for idx in range(n):
                if idx in override_positions:
                    g = p2[idx]
                    if g[0] not in used_ids:
                        child_genes.append(g)
                        used_ids.add(g[0])
                        continue
                g = p1[idx]
                if g[0] not in used_ids:
                    child_genes.append(g)
                    used_ids.add(g[0])

            # Safety net: any session still missing (rare) comes from p1.
            if len(child_genes) < n:
                for g in p1:
                    if g[0] not in used_ids:
                        child_genes.append(g)
                        used_ids.add(g[0])

            p_child, st_child = evaluate(child_genes)
            if p_child is None:
                # Crossover broke feasibility; mutate p1 locally instead.
                _, st1 = evaluate(p1)
                st_child = st1.clone() if st1 else initial_state.clone()
                st_child = _k_local(st_child, ctx, units,
                                    k=max(1, int(mutation_rate * 20)))
                child_genes = _encode(st_child)
            else:
                # Light local search on top of successful crossover.
                st_child = _k_local(st_child, ctx, units,
                                    k=max(1, int(mutation_rate * 20)))
                child_genes = _encode(st_child)

            new_pop.append(child_genes)

        population = new_pop
        history.append(best_penalty)
        if verbose and gen % 10 == 0:
            print(f"    gen {gen:4d}  best = {best_penalty}  "
                  f"cache = {len(cache)}")

    final_state = _decode(best_genes, ctx, units)
    return GARun(
        best_penalty=best_penalty,
        best_state=final_state,
        history=history,
        generation_reached=generations,
        initial_penalty=initial_penalty,
    )
