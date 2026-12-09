"""Restore the database to the clean 235-session base dataset.

Removes everything the historical import added:
  - HISTORICAL timetable + its timetable_entries
  - Course offerings whose teacher has an H- prefix
  - Historical sections, programs, courses, teachers, rooms
  - Historical-only time slots (7-12 per day)

Keeps the seed data intact (90 offerings, 35 teachers, 16 sections,
17 rooms, 30 time slots) so `run_greedy` returns 235/235 again.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.models.academic import Course, Program, Section
from app.models.resources import Room, Teacher, User, UserRole
from app.models.scheduling import (
    CourseOffering,
    TeacherAvailability,
    Timetable,
    TimetableEntry,
    TimeSlot,
)


async def main():
    async with AsyncSessionLocal() as db:
        # 1. Delete HISTORICAL timetable(s)
        tt_hist = (await db.execute(
            select(Timetable).where(Timetable.algorithm_name == "HISTORICAL")
        )).scalars().all()
        for tt in tt_hist:
            await db.execute(
                delete(TimetableEntry).where(TimetableEntry.timetable_id == tt.id)
            )
            await db.delete(tt)
        print(f"  deleted {len(tt_hist)} historical timetable(s)")

        # 2. Find historical teachers (H- prefix)
        hist_teachers = (await db.execute(
            select(Teacher).where(Teacher.employee_code.like("H-%"))
        )).scalars().all()
        hist_teacher_ids = {t.id for t in hist_teachers}
        print(f"  found {len(hist_teacher_ids)} historical teachers")

        # 3. Delete historical course offerings
        if hist_teacher_ids:
            hist_offerings = (await db.execute(
                select(CourseOffering).where(
                    CourseOffering.teacher_id.in_(hist_teacher_ids)
                )
            )).scalars().all()
            hist_offering_ids = [o.id for o in hist_offerings]
            if hist_offering_ids:
                await db.execute(
                    delete(TimetableEntry).where(
                        TimetableEntry.course_offering_id.in_(hist_offering_ids)
                    )
                )
                await db.execute(
                    delete(CourseOffering).where(
                        CourseOffering.id.in_(hist_offering_ids)
                    )
                )
            print(f"  deleted {len(hist_offering_ids)} historical offerings")

        # 4. Delete historical sections (not in seed list)
        seed_section_names = {
            "BSCS-3A", "BSCS-3B", "BSCS-5A", "BSCS-5B", "BSCS-7A", "BSCS-7B",
            "BSSE-3A", "BSSE-5A", "BSSE-7A",
            "BBA-1A", "BBA-1B", "BBA-3A", "BBA-5A",
            "BSEE-3A", "BSEE-5A", "BSEE-7A",
        }
        all_sections = (await db.execute(select(Section))).scalars().all()
        hist_sections = [s for s in all_sections if s.name not in seed_section_names]
        if hist_sections:
            hist_section_ids = [s.id for s in hist_sections]
            await db.execute(
                delete(CourseOffering).where(
                    CourseOffering.section_id.in_(hist_section_ids)
                )
            )
            await db.execute(
                delete(Section).where(Section.id.in_(hist_section_ids))
            )
            print(f"  deleted {len(hist_section_ids)} historical sections")

        # 5. Delete historical programs
        seed_programs = {"BSCS", "BSSE", "BBA", "BSEE"}
        all_programs = (await db.execute(select(Program))).scalars().all()
        hist_programs = [p for p in all_programs if p.code not in seed_programs]
        if hist_programs:
            hist_program_ids = [p.id for p in hist_programs]
            await db.execute(delete(Program).where(Program.id.in_(hist_program_ids)))
            print(f"  deleted {len(hist_program_ids)} historical programs")

        # 6. Delete historical courses (not CS-/SE-/BBA-/EE-)
        all_courses = (await db.execute(select(Course))).scalars().all()
        hist_courses = [
            c for c in all_courses
            if not c.code.startswith(("CS-", "SE-", "BBA-", "EE-"))
        ]
        if hist_courses:
            hist_course_ids = [c.id for c in hist_courses]
            await db.execute(delete(Course).where(Course.id.in_(hist_course_ids)))
            print(f"  deleted {len(hist_course_ids)} historical courses")

        # 7. Delete historical rooms (not LH-/LAB-)
        all_rooms = (await db.execute(select(Room))).scalars().all()
        hist_rooms = [
            r for r in all_rooms
            if not (r.room_code.startswith("LH-") or r.room_code.startswith("LAB-"))
        ]
        if hist_rooms:
            hist_room_ids = [r.id for r in hist_rooms]
            await db.execute(delete(Room).where(Room.id.in_(hist_room_ids)))
            print(f"  deleted {len(hist_room_ids)} historical rooms")

        # 8. Delete historical teachers and their users
        if hist_teachers:
            user_ids = [t.user_id for t in hist_teachers]
            await db.execute(delete(Teacher).where(Teacher.id.in_(hist_teacher_ids)))
            await db.execute(
                delete(User).where(
                    User.id.in_(user_ids),
                    User.role == UserRole.TEACHER,
                )
            )
            print(f"  deleted {len(hist_teachers)} historical teachers")

        # 9. Delete time slots 7-12 per day
        extra_slots = (await db.execute(
            select(TimeSlot).where(TimeSlot.slot_number > 6)
        )).scalars().all()
        if extra_slots:
            slot_ids = [s.id for s in extra_slots]
            await db.execute(
                delete(TeacherAvailability).where(
                    TeacherAvailability.time_slot_id.in_(slot_ids)
                )
            )
            await db.execute(delete(TimeSlot).where(TimeSlot.id.in_(slot_ids)))
            print(f"  deleted {len(slot_ids)} extra time slots (7-12)")

        await db.commit()

        # 10. Report final counts
        teachers = len((await db.execute(select(Teacher))).scalars().all())
        sections = len((await db.execute(select(Section))).scalars().all())
        rooms = len((await db.execute(select(Room))).scalars().all())
        offerings = len((await db.execute(select(CourseOffering))).scalars().all())
        slots = len((await db.execute(select(TimeSlot))).scalars().all())
        courses = len((await db.execute(select(Course))).scalars().all())

        print(f"\n=== Restored to base dataset ===")
        print(f"  Teachers  : {teachers} (expect 35)")
        print(f"  Sections  : {sections} (expect 16)")
        print(f"  Rooms     : {rooms} (expect 17)")
        print(f"  Courses   : {courses} (expect 101)")
        print(f"  Offerings : {offerings} (expect 90)")
        print(f"  Slots     : {slots} (expect 30)")


if __name__ == "__main__":
    asyncio.run(main())
