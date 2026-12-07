"""
Seed the IUTSOS database with the minimum dataset required by the CCP spec.

Run from backend/:
    python -m scripts.seed_database
"""

import asyncio
import random
import sys
from datetime import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.academic import (
    AcademicTerm, Course, Department, Program, Section,
)
from app.models.resources import (
    Room, RoomType, Student, Teacher, User, UserRole,
)
from app.models.scheduling import (
    AvailabilityStatus, CourseOffering, TeacherAvailability,
    TimeSlot, WeekDay,
)
from app.services.auth_service import hash_password

random.seed(42)

DEPARTMENTS = [
    ("Computer Science", "CS"),
    ("Software Engineering", "SE"),
    ("Business Administration", "BBA"),
    ("Electrical Engineering", "EE"),
]

PROGRAMS = [
    ("BSCS", "Bachelor of Science in Computer Science", "CS", 8),
    ("BSSE", "Bachelor of Science in Software Engineering", "SE", 8),
    ("BBA", "Bachelor of Business Administration", "BBA", 8),
    ("BSEE", "Bachelor of Science in Electrical Engineering", "EE", 8),
]

COURSE_POOL = {
    "CS": [
        "Programming Fundamentals", "Object Oriented Programming", "Data Structures",
        "Database Systems", "Operating Systems", "Computer Networks",
        "Artificial Intelligence", "Machine Learning", "Web Engineering",
        "Software Engineering", "Discrete Structures", "Design & Analysis of Algorithms",
        "Theory of Automata", "Computer Architecture", "Parallel & Distributed Computing",
        "Information Security", "Cloud Computing", "Digital Logic Design",
        "Compiler Construction", "Human Computer Interaction", "Linear Algebra",
        "Probability & Statistics", "Calculus & Analytical Geometry", "Data Science",
        "Big Data Analytics", "Computer Graphics", "Mobile Application Development",
    ],
    "SE": [
        "Software Design & Architecture", "Software Project Management", "Software Quality Engineering",
        "Requirements Engineering", "Agile Software Development", "Formal Methods",
        "Software Construction", "Software Re-engineering", "Advanced Database Systems",
        "Enterprise Application Development", "Software Metrics", "Verification & Validation",
    ],
    "BBA": [
        "Principles of Management", "Financial Accounting", "Marketing Management",
        "Business Statistics", "Organizational Behavior", "Microeconomics",
        "Macroeconomics", "Business Communication", "Business Law", "Human Resource Management",
        "Operations Management", "Business Ethics", "Entrepreneurship", "Corporate Finance",
    ],
    "EE": [
        "Circuit Analysis", "Digital Electronics", "Signals & Systems", "Electromagnetic Fields",
        "Control Systems", "Power Systems", "Microprocessors", "Communication Systems",
    ],
}


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        # --- Departments ------------------------------------------------------
        depts: dict[str, Department] = {}
        for name, code in DEPARTMENTS:
            existing = (await db.execute(
                select(Department).where(Department.code == code)
            )).scalar_one_or_none()
            if existing:
                depts[code] = existing
                continue
            d = Department(name=name, code=code, description=f"{name} department at BULC")
            db.add(d)
            depts[code] = d
        await db.flush()

        # --- Programs ---------------------------------------------------------
        programs: dict[str, Program] = {}
        for code, name, dept_code, duration in PROGRAMS:
            existing = (await db.execute(
                select(Program).where(Program.code == code)
            )).scalar_one_or_none()
            if existing:
                programs[code] = existing
                continue
            p = Program(
                department_id=depts[dept_code].id,
                name=name, code=code,
                degree_level="Undergraduate",
                duration_semesters=duration,
            )
            db.add(p)
            programs[code] = p
        await db.flush()

        # --- Academic Term ----------------------------------------------------
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one_or_none()
        if not term:
            term = AcademicTerm(
                name="Fall 2026", academic_year="2026-2027",
                semester_type="FALL", start_date="2026-09-01",
                end_date="2026-12-31", is_active=True,
            )
            db.add(term)
            await db.flush()

        # --- Time slots: 5 days x 6 slots = 30 slots ------------------------
        days = [WeekDay.MONDAY, WeekDay.TUESDAY, WeekDay.WEDNESDAY,
                WeekDay.THURSDAY, WeekDay.FRIDAY]
        slot_times = [
            (time(8, 30), time(9, 30)),
            (time(9, 30), time(10, 30)),
            (time(10, 30), time(11, 30)),
            (time(11, 30), time(12, 30)),
            (time(13, 30), time(14, 30)),   # skips Friday 12:30–13:30 prayer
            (time(14, 30), time(15, 30)),
        ]
        existing_slots = (await db.execute(select(TimeSlot))).scalars().all()
        if not existing_slots:
            for day in days:
                for idx, (start, end) in enumerate(slot_times, start=1):
                    db.add(TimeSlot(
                        day=day, slot_number=idx,
                        start_time=start, end_time=end,
                        is_break=False,
                    ))
            await db.flush()
        all_slots = (await db.execute(select(TimeSlot).order_by(TimeSlot.id))).scalars().all()

        # --- Rooms: 8 lecture halls + 5 labs --------------------------------
        existing_rooms = (await db.execute(select(Room))).scalars().all()
        if not existing_rooms:
            for i in range(1, 9):
                db.add(Room(
                    room_code=f"LH-{i:02d}", building="Main Block",
                    floor=(i - 1) // 4 + 1, capacity=60,
                    room_type=RoomType.LECTURE_HALL,
                ))
            for i in range(1, 6):
                db.add(Room(
                    room_code=f"LAB-{i:02d}", building="CS Block",
                    floor=1, capacity=35, room_type=RoomType.LABORATORY,
                ))
            await db.flush()

        # --- Courses: build 101+ unique courses -----------------------------
        existing_courses = (await db.execute(select(Course))).scalars().all()
        if not existing_courses:
            counter = {"CS": 100, "SE": 200, "BBA": 300, "EE": 400}
            created = 0
            for dept_code, titles in COURSE_POOL.items():
                dept_id = depts[dept_code].id
                for title in titles:
                    counter[dept_code] += 1
                    is_lab = "Lab" in title or "Laboratory" in title
                    db.add(Course(
                        department_id=dept_id,
                        code=f"{dept_code}-{counter[dept_code]}",
                        title=title,
                        credit_hours=3,
                        lecture_hours=0 if is_lab else 3,
                        lab_hours=3 if is_lab else 0,
                        course_type="LAB" if is_lab else "LECTURE",
                    ))
                    created += 1
            await db.flush()
            # top up to at least 101 if needed
            while created < 101:
                dept_code = "CS"
                counter[dept_code] += 1
                db.add(Course(
                    department_id=depts[dept_code].id,
                    code=f"CS-{counter[dept_code]}",
                    title=f"Elective Topic {counter[dept_code]}",
                    credit_hours=3, lecture_hours=3, lab_hours=0,
                    course_type="LECTURE",
                ))
                created += 1
            await db.flush()

        courses = (await db.execute(select(Course))).scalars().all()

        # --- Sections: 16 ---------------------------------------------------
        existing_sections = (await db.execute(select(Section))).scalars().all()
        if not existing_sections:
            program_map = {
                "BSCS": ["BSCS-3A", "BSCS-3B", "BSCS-5A", "BSCS-5B",
                         "BSCS-7A", "BSCS-7B"],
                "BSSE": ["BSSE-3A", "BSSE-5A", "BSSE-7A"],
                "BBA":  ["BBA-1A", "BBA-1B", "BBA-3A", "BBA-5A"],
                "BSEE": ["BSEE-3A", "BSEE-5A", "BSEE-7A"],
            }
            for prog_code, section_names in program_map.items():
                for s_name in section_names:
                    sem = int("".join(c for c in s_name if c.isdigit())[:1])
                    db.add(Section(
                        program_id=programs[prog_code].id,
                        academic_term_id=term.id,
                        name=s_name,
                        batch_year=2026 - sem,
                        semester_number=sem,
                        student_strength=random.choice([25, 30, 35, 40, 50]),
                    ))
            await db.flush()

        sections = (await db.execute(select(Section))).scalars().all()

        # --- Teachers: 35 ----------------------------------------------------
        existing_teachers = (await db.execute(select(Teacher))).scalars().all()
        if not existing_teachers:
            admin_pwd = hash_password("Admin@123456")
            dept_cycle = ["CS"] * 14 + ["SE"] * 8 + ["BBA"] * 8 + ["EE"] * 5
            for idx in range(1, 36):
                email = f"teacher{idx:03d}@bulc.edu.pk"
                u = User(
                    email=email, full_name=f"Teacher {idx:03d}",
                    hashed_password=admin_pwd, role=UserRole.TEACHER,
                )
                db.add(u)
                await db.flush()
                db.add(Teacher(
                    user_id=u.id,
                    department_id=depts[dept_cycle[idx - 1]].id,
                    employee_code=f"T-{idx:03d}",
                    designation=random.choice(["Lecturer", "Assistant Professor",
                                               "Associate Professor", "Professor"]),
                    employment_type=random.choice(["FULL_TIME"] * 8 + ["PART_TIME"]),
                    max_weekly_hours=random.choice([12, 15, 18]),
                ))
            await db.flush()

        teachers = (await db.execute(select(Teacher))).scalars().all()

        # --- Teacher availability: each teacher unavailability marks -------
        existing_avail = (await db.execute(select(TeacherAvailability))).scalars().all()
        if not existing_avail:
            for t in teachers:
                unavailable = random.sample(all_slots, k=random.randint(4, 8))
                unavailable_ids = {s.id for s in unavailable}
                for slot in all_slots:
                    status = (
                        AvailabilityStatus.UNAVAILABLE if slot.id in unavailable_ids
                        else AvailabilityStatus.AVAILABLE
                    )
                    db.add(TeacherAvailability(
                        teacher_id=t.id, time_slot_id=slot.id,
                        status=status,
                        preference_weight=random.randint(0, 5) if status == AvailabilityStatus.AVAILABLE else 0,
                    ))
            await db.flush()

        # --- Course offerings: each section gets 5-6 offerings -------------
        existing_offerings = (await db.execute(select(CourseOffering))).scalars().all()
        if not existing_offerings:
            for section in sections:
                sample_courses = random.sample(courses, k=random.randint(5, 6))
                for course in sample_courses:
                    eligible = [t for t in teachers if t.department_id == course.department_id]
                    teacher = random.choice(eligible) if eligible else random.choice(teachers)
                    db.add(CourseOffering(
                        course_id=course.id,
                        section_id=section.id,
                        academic_term_id=term.id,
                        teacher_id=teacher.id,
                        required_lecture_hours=3 if course.course_type != "LAB" else 0,
                        required_lab_hours=3 if course.course_type == "LAB" else 0,
                    ))
            await db.flush()

        # --- Students (optional but useful for elective enrollment) --------
        existing_students = (await db.execute(select(Student))).scalars().all()
        if not existing_students:
            student_pwd = hash_password("Student@123456")
            enroll_idx = 1000
            for section in sections:
                for _ in range(3):       # 3 sample students per section = 48
                    enroll_idx += 1
                    u = User(
                        email=f"student{enroll_idx}@bulc.edu.pk",
                        full_name=f"Student {enroll_idx}",
                        enrollment_number=f"BULC-{enroll_idx}",
                        hashed_password=student_pwd,
                        role=UserRole.STUDENT,
                    )
                    db.add(u)
                    await db.flush()
                    db.add(Student(
                        user_id=u.id, section_id=section.id,
                        enrollment_number=f"BULC-{enroll_idx}",
                    ))
            await db.flush()

        await db.commit()

        # --- Report ---------------------------------------------------------
        total_departments = len((await db.execute(select(Department))).scalars().all())
        total_programs    = len((await db.execute(select(Program))).scalars().all())
        total_courses     = len((await db.execute(select(Course))).scalars().all())
        total_sections    = len((await db.execute(select(Section))).scalars().all())
        total_teachers    = len((await db.execute(select(Teacher))).scalars().all())
        total_rooms       = len((await db.execute(select(Room))).scalars().all())
        total_slots       = len((await db.execute(select(TimeSlot))).scalars().all())
        total_offerings   = len((await db.execute(select(CourseOffering))).scalars().all())

        print("\n=== IUTSOS seed complete ===")
        print(f"  Departments   : {total_departments}")
        print(f"  Programs      : {total_programs}")
        print(f"  Courses       : {total_courses}   (CCP minimum: 101)")
        print(f"  Sections      : {total_sections}   (CCP minimum: 16)")
        print(f"  Teachers      : {total_teachers}   (CCP minimum: 35)")
        print(f"  Rooms         : {total_rooms}   (CCP minimum: 8 lecture + 5 lab)")
        print(f"  Time slots    : {total_slots}   (CCP target: 30)")
        print(f"  Offerings     : {total_offerings}")
        print("============================\n")


if __name__ == "__main__":
    asyncio.run(seed())