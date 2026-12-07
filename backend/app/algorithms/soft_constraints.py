"""Nine soft constraints + weighted objective."""

from __future__ import annotations

import statistics
from collections import defaultdict

from app.algorithms.domain import Availability, SessionType, SchedulingContext, TimetableState


def student_gaps(state: TimetableState, ctx: SchedulingContext) -> int:
    by = defaultdict(list)
    for s in state.sessions.values():
        for sid in s.slot_ids:
            slot = ctx.slots[sid]
            by[(s.section_id, slot.day)].append(slot.slot_number)
    total = 0
    for nums in by.values():
        nums = sorted(set(nums))
        if len(nums) >= 2:
            total += (nums[-1] - nums[0] + 1) - len(nums)
    return total


def consecutive_lectures(state: TimetableState, ctx: SchedulingContext) -> int:
    excess = 0
    for dim in ("teacher", "section"):
        by = defaultdict(list)
        for s in state.sessions.values():
            rid = s.teacher_id if dim == "teacher" else s.section_id
            if rid is None:
                continue
            for sid in s.slot_ids:
                slot = ctx.slots[sid]
                by[(rid, slot.day)].append(slot.slot_number)
        for nums in by.values():
            nums = sorted(set(nums))
            run = 1
            for i in range(1, len(nums)):
                if nums[i] == nums[i - 1] + 1:
                    run += 1
                    if run > 3:
                        excess += 1
                else:
                    run = 1
    return excess


def teacher_preferences(state: TimetableState, ctx: SchedulingContext) -> int:
    total = 0
    for s in state.sessions.values():
        if s.teacher_id is None:
            continue
        for sid in s.slot_ids:
            if ctx.availability.get((s.teacher_id, sid), Availability.AVAILABLE) != Availability.PREFERRED:
                total += 1
    return total


def course_day_spread(state: TimetableState, ctx: SchedulingContext) -> int:
    counts = defaultdict(lambda: defaultdict(int))
    for s in state.sessions.values():
        for sid in s.slot_ids:
            counts[s.offering_id][ctx.slots[sid].day] += 1
    penalty = 0
    for days in counts.values():
        for c in days.values():
            if c > 1:
                penalty += (c - 1) ** 2
    return penalty


def building_movement(state: TimetableState, ctx: SchedulingContext) -> int:
    by = defaultdict(set)
    for s in state.sessions.values():
        building = ctx.rooms[s.room_id].building
        for sid in s.slot_ids:
            by[(s.section_id, ctx.slots[sid].day)].add(building)
    return sum(len(b) - 1 for b in by.values() if len(b) > 1)


def teacher_daily_balance(state: TimetableState, ctx: SchedulingContext) -> int:
    by = defaultdict(lambda: defaultdict(int))
    for s in state.sessions.values():
        if s.teacher_id is None:
            continue
        for sid in s.slot_ids:
            by[s.teacher_id][ctx.slots[sid].day] += 1
    penalty = 0.0
    for vals in by.values():
        hours = list(vals.values())
        if len(hours) >= 2:
            penalty += statistics.pstdev(hours)
    return int(round(penalty))


def last_slot_theory(state: TimetableState, ctx: SchedulingContext) -> int:
    last = {}
    for slot in ctx.slots.values():
        last[slot.day] = max(last.get(slot.day, 0), slot.slot_number)
    penalty = 0
    for s in state.sessions.values():
        if s.session_type != SessionType.LECTURE:
            continue
        for sid in s.slot_ids:
            slot = ctx.slots[sid]
            if slot.slot_number == last.get(slot.day):
                penalty += 1
    return penalty


def university_events(state, ctx) -> int:
    return 0


def student_requests(state, ctx) -> int:
    return 0


def workload_fairness(state: TimetableState, ctx: SchedulingContext) -> int:
    hours = [state.teacher_weekly_hours(tid) for tid in ctx.teachers]
    if len(hours) < 2:
        return 0
    return int(round(statistics.pstdev(hours)))


WEIGHTS = {
    "student_gaps": 25,
    "teacher_preferences": 20,
    "workload_balance": 15,
    "consecutive": 15,
    "course_spread": 10,
    "building_movement": 5,
    "last_slot": 5,
    "fairness": 5,
}


def score(state: TimetableState, ctx: SchedulingContext) -> dict:
    raw = {
        "student_gaps": student_gaps(state, ctx),
        "teacher_preferences": teacher_preferences(state, ctx),
        "workload_balance": teacher_daily_balance(state, ctx),
        "consecutive": consecutive_lectures(state, ctx),
        "course_spread": course_day_spread(state, ctx),
        "building_movement": building_movement(state, ctx),
        "last_slot": last_slot_theory(state, ctx),
        "fairness": workload_fairness(state, ctx),
        "university_events": university_events(state, ctx),
        "student_requests": student_requests(state, ctx),
    }
    weighted = sum(WEIGHTS.get(k, 0) * v for k, v in raw.items())
    return {"raw": raw, "weighted": weighted}
