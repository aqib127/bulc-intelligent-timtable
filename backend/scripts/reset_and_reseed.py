"""
Rebuild the scheduling layer with realistic proportions.

Preserves:  departments, programs, courses (edited in place), sections, teachers, students
Rebuilds:   rooms, course offerings, teacher availability

Fixes the room-saturation bug: 270 lecture-hours ÷ 30 slots needs ≥9 lecture
halls; the original seed had 8. This script creates 12 lecture halls + 5 labs,
marks ~15% of CS/SE courses as LAB, load-balances teacher assignment, and makes
~30% of AVAILABLE slots PREFERRED so GA/SA have a real soft objective to chase.
"""

import asyncio
import random

from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm, Course, Section
from app.models.resources import Room, RoomType, Teacher
from app.models.scheduling import (
    AvailabilityStatus,
    CourseOffering,
    TeacherAvailability,
    TimeSlot,
)

random.seed(1337)


async def main() -> None:
    async with AsyncSessionLocal() as db:
        # ---- 1. Wipe scheduling state ----------------------------------
        await db.execute(delete(TeacherAvailability))
        await db.execute(delete(CourseOffering))
        await db.execute(delete(Room))
        await db.commit()
        print("cleared teacher_availabilities, course_offerings, rooms")

        # ---- 2. Rebuild rooms: 12 lecture halls + 5 labs ---------------
        for i in range(1, 13):
            db.add(Room(
                room_code=f"LH-{i:02d}",
                building="Main Block",
                floor=(i - 1) // 4 + 1,
                capacity=60,
                room_type=RoomType.LECTURE_HALL,
            ))
        for i in range(1, 6):
            db.add(Room(
                room_code=f"LAB-{i:02d}",
                building="CS Block",
                floor=1,
                capacity=50,        # must fit max section strength (CCP: 25/50)
                room_type=RoomType.LABORATORY,
            ))
        await db.flush()
        print("created 12 lecture halls + 5 labs")

        # ---- 3. Promote ~15% of CS/SE courses to LAB -------------------
        courses = (await db.execute(select(Course))).scalars().all()
        candidates = [
            c for c in courses
            if c.department_id in (1, 2)
            and c.course_type == "LECTURE"
            and "Lab" not in c.title
        ]
        n_promote = max(10, len(candidates) // 6)
        promoted = 0
        for c in random.sample(candidates, k=min(n_promote, len(candidates))):
            c.course_type = "LAB"
            c.lecture_hours = 0
            c.lab_hours = 3
            c.title = f"{c.title} Lab"
            promoted += 1
        await db.flush()
        print(f"promoted {promoted} courses to LAB type")

        # ---- 4. Bump teacher max hours so no teacher is trivially full -
        teachers = (await db.execute(select(Teacher))).scalars().all()
        for t in teachers:
            t.max_weekly_hours = max(t.max_weekly_hours, 18)
        await db.flush()
        print(f"raised {len(teachers)} teachers to max ≥18 hours")

        # ---- 5. Load-balanced offering assignment ----------------------
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()

        sections = (await db.execute(
            select(Section).where(Section.academic_term_id == term.id)
        )).scalars().all()

        by_dept: dict[int, list[Teacher]] = {}
        for t in teachers:
            by_dept.setdefault(t.department_id, []).append(t)

        teacher_hours = {t.id: 0 for t in teachers}

        offerings_added = 0
        for section in sections:
            sample_courses = random.sample(courses, k=random.randint(5, 6))
            used_in_section: set[int] = set()
            for course in sample_courses:
                required_hours = 3
                eligible = [
                    t for t in by_dept.get(course.department_id, [])
                    if t.id not in used_in_section
                    and teacher_hours[t.id] + required_hours <= t.max_weekly_hours
                ]
                if not eligible:
                    eligible = [
                        t for t in by_dept.get(course.department_id, [])
                        if teacher_hours[t.id] + required_hours <= t.max_weekly_hours
                    ]
                if not eligible:
                    eligible = by_dept.get(course.department_id, teachers)

                teacher = min(eligible, key=lambda t: teacher_hours[t.id])
                teacher_hours[teacher.id] += required_hours
                used_in_section.add(teacher.id)

                db.add(CourseOffering(
                    course_id=course.id,
                    section_id=section.id,
                    academic_term_id=term.id,
                    teacher_id=teacher.id,
                    required_lecture_hours=3 if course.course_type != "LAB" else 0,
                    required_lab_hours=3 if course.course_type == "LAB" else 0,
                ))
                offerings_added += 1
        await db.flush()
        print(f"created {offerings_added} offerings (load-balanced)")
        print(f"  teacher hours: max={max(teacher_hours.values())} "
              f"min={min(teacher_hours.values())} "
              f"avg={sum(teacher_hours.values()) / len(teacher_hours):.1f}")

        # ---- 6. Regenerate availability: 30% PREFERRED -----------------
        slots = (await db.execute(select(TimeSlot))).scalars().all()
        for t in teachers:
            unavailable = {s.id for s in random.sample(slots, k=random.randint(3, 6))}
            for slot in slots:
                if slot.id in unavailable:
                    status = AvailabilityStatus.UNAVAILABLE
                    weight = 0
                elif random.random() < 0.30:
                    status = AvailabilityStatus.PREFERRED
                    weight = random.randint(3, 5)
                else:
                    status = AvailabilityStatus.AVAILABLE
                    weight = random.randint(0, 2)
                db.add(TeacherAvailability(
                    teacher_id=t.id,
                    time_slot_id=slot.id,
                    status=status,
                    preference_weight=weight,
                ))
        await db.commit()
        print("regenerated availability with ~30% PREFERRED slots")

        # ---- 7. Report -------------------------------------------------
        n_rooms = len((await db.execute(select(Room))).scalars().all())
        n_lab_courses = len([c for c in courses if c.course_type == "LAB"])
        n_offerings = len((await db.execute(select(CourseOffering))).scalars().all())
        print(f"\n=== reset complete ===")
        print(f"  rooms         : {n_rooms} (12 lecture + 5 lab)")
        print(f"  lab courses   : {n_lab_courses}")
        print(f"  offerings     : {n_offerings}")
        print(f"  lecture-hours : (compute from run_greedy)")
        print(f"  lab-hours     : (compute from run_greedy)")


if __name__ == "__main__":
    asyncio.run(main())
