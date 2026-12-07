"""
Unit sanity tests for the hard-constraint predicates.

Run from backend/:
    python -m scripts.test_constraints
"""

from app.algorithms.domain import (
    Availability, Room, ScheduledSession, SchedulingContext,
    Section, SessionType, Slot, Teacher, TimetableState, WeekDay,
)
from app.algorithms.hard_constraints import (
    all_violations, check_friday_prayer, check_room_capacity,
    check_teacher_availability, check_teacher_clash,
)


def make_context() -> SchedulingContext:
    teachers = {1: Teacher(id=1, department_id=1, max_weekly_hours=18)}
    rooms = {
        10: Room(id=10, room_code="LH-01", capacity=60, is_lab=False),
        11: Room(id=11, room_code="LAB-01", capacity=35, is_lab=True),
    }
    slots = {
        100: Slot(id=100, day=WeekDay.MONDAY, slot_number=1),
        101: Slot(id=101, day=WeekDay.MONDAY, slot_number=2),
        102: Slot(id=102, day=WeekDay.MONDAY, slot_number=3),
        200: Slot(id=200, day=WeekDay.FRIDAY, slot_number=4),  # prayer
    }
    sections = {5: Section(id=5, program_id=1, student_strength=50)}
    availability = {
        (1, 100): Availability.AVAILABLE,
        (1, 101): Availability.AVAILABLE,
        (1, 102): Availability.UNAVAILABLE,   # teacher is not available here
        (1, 200): Availability.AVAILABLE,
    }
    return SchedulingContext(
        teachers=teachers, rooms=rooms, slots=slots, sections=sections,
        units=(), availability=availability,
        friday_prayer_slot_ids=frozenset({200}),
    )


def run() -> None:
    ctx = make_context()
    state = TimetableState()

    lecture = ScheduledSession(
        session_id=1, offering_id=1, course_id=1, section_id=5,
        teacher_id=1, session_type=SessionType.LECTURE,
        room_id=10, slot_ids=(100,),
    )

    # 1. Baseline: fresh state, valid placement
    assert all_violations(lecture, ctx, state) == [], "clean placement should pass"
    print("PASS  clean placement accepted")

    # 2. H2: room double-booked
    state.add(lecture)
    same_room_same_slot = ScheduledSession(
        session_id=2, offering_id=2, course_id=2, section_id=5,
        teacher_id=1, session_type=SessionType.LECTURE,
        room_id=10, slot_ids=(100,),
    )
    codes = {v.code for v in all_violations(same_room_same_slot, ctx, state)}
    assert "H2_room_clash" in codes and "H1_teacher_clash" in codes
    print("PASS  room+teacher clash detected:", sorted(codes))

    # 3. H6: teacher unavailable
    unavailable_placement = ScheduledSession(
        session_id=3, offering_id=3, course_id=3, section_id=5,
        teacher_id=1, session_type=SessionType.LECTURE,
        room_id=10, slot_ids=(102,),
    )
    assert check_teacher_availability(unavailable_placement, ctx, state) is not None
    print("PASS  teacher availability enforced")

    # 4. H4: capacity
    overflow_ctx = make_context()
    overflow_ctx = SchedulingContext(
        teachers=overflow_ctx.teachers,
        rooms={**overflow_ctx.rooms,
               12: Room(id=12, room_code="LH-TINY", capacity=10, is_lab=False)},
        slots=overflow_ctx.slots, sections=overflow_ctx.sections,
        units=overflow_ctx.units, availability=overflow_ctx.availability,
        friday_prayer_slot_ids=overflow_ctx.friday_prayer_slot_ids,
    )
    tiny_room = ScheduledSession(
        session_id=4, offering_id=4, course_id=4, section_id=5,
        teacher_id=1, session_type=SessionType.LECTURE,
        room_id=12, slot_ids=(100,),
    )
    assert check_room_capacity(tiny_room, overflow_ctx, TimetableState()) is not None
    print("PASS  capacity enforced")

    # 5. H9: Friday prayer
    prayer = ScheduledSession(
        session_id=5, offering_id=5, course_id=5, section_id=5,
        teacher_id=1, session_type=SessionType.LECTURE,
        room_id=10, slot_ids=(200,),
    )
    assert check_friday_prayer(prayer, ctx, TimetableState()) is not None
    print("PASS  Friday prayer window protected")

    # 6. Remove and re-check (index integrity)
    state.remove(1)
    assert not state.teacher_busy(1, 100)
    assert not state.room_busy(10, 100)
    print("PASS  state.remove() cleans indexes")

    print("\nAll hard-constraint sanity tests passed.")


if __name__ == "__main__":
    run()