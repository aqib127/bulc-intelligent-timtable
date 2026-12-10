"""Import historical CSVs into the IUTSOS DB."""
import asyncio, csv, sys
from datetime import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm, Course, Department, Program, Section
from app.models.resources import Room, RoomType, Teacher, User, UserRole
from app.models.scheduling import CourseOffering, Timetable, TimetableEntry, TimeSlot, WeekDay
from app.services.auth_service import hash_password


def rows(p):
    with open(p, newline="") as f:
        yield from csv.DictReader(f)


def pt(s):
    h, m = s.split(":"); return time(int(h), int(m))


async def run(csv_dir: Path):
    if not (csv_dir/"departments.csv").exists():
        sys.exit(f"Missing CSVs in {csv_dir}")

    async with AsyncSessionLocal() as db:
        dept = (await db.execute(select(Department).where(Department.code=="CS"))).scalar_one_or_none()
        if not dept:
            dept = Department(name="Computer Science", code="CS", description="BULC CS")
            db.add(dept); await db.flush()
        print(f"Department: {dept.code}")

        pm = {}
        for r in rows(csv_dir/"programs.csv"):
            p = (await db.execute(select(Program).where(Program.code==r["code"]))).scalar_one_or_none()
            if not p:
                p = Program(department_id=dept.id, name=r["name"], code=r["code"],
                            degree_level=r["degree_level"],
                            duration_semesters=int(r["duration_semesters"]))
                db.add(p); await db.flush()
            pm[r["code"]] = p
        print(f"Programs: {len(pm)}")

        term = (await db.execute(select(AcademicTerm).where(AcademicTerm.name=="Fall 2026"))).scalar_one_or_none()
        if not term:
            term = AcademicTerm(name="Fall 2026", academic_year="2026-2027",
                                semester_type="FALL", is_active=True)
            db.add(term); await db.flush()
        print(f"Term: {term.name}")

        sm = {}
        for r in rows(csv_dir/"sections.csv"):
            prog = pm.get(r["program_code"])
            if not prog: continue
            s = (await db.execute(select(Section).where(
                Section.program_id==prog.id, Section.name==r["name"],
                Section.academic_term_id==term.id))).scalar_one_or_none()
            if not s:
                s = Section(program_id=prog.id, academic_term_id=term.id,
                            name=r["name"], batch_year=int(r["batch_year"]),
                            semester_number=int(r["semester_number"]),
                            student_strength=int(r["student_strength"]))
                db.add(s); await db.flush()
            sm[r["name"]] = s
        print(f"Sections: {len(sm)}")

        cm = {}
        for r in rows(csv_dir/"courses.csv"):
            c = (await db.execute(select(Course).where(Course.code==r["code"]))).scalar_one_or_none()
            if not c:
                c = Course(department_id=dept.id, code=r["code"], title=r["title"],
                           credit_hours=int(r["credit_hours"]),
                           lecture_hours=int(r["lecture_hours"]),
                           lab_hours=int(r["lab_hours"]),
                           course_type=r["course_type"])
                db.add(c); await db.flush()
            cm[r["code"]] = c
        print(f"Courses: {len(cm)}")

        tm = {}
        for r in rows(csv_dir/"teachers.csv"):
            u = (await db.execute(select(User).where(User.email==r["email"]))).scalar_one_or_none()
            if not u:
                u = User(email=r["email"], full_name=r["full_name"],
                         hashed_password=hash_password("Teacher@123456"),
                         role=UserRole.TEACHER, is_active=True)
                db.add(u); await db.flush()
                t = Teacher(user_id=u.id, department_id=dept.id,
                            employee_code=r["employee_code"],
                            max_weekly_hours=int(r["max_weekly_hours"]))
                db.add(t); await db.flush()
                tm[r["email"]] = t
            else:
                t = (await db.execute(select(Teacher).where(Teacher.user_id==u.id))).scalar_one_or_none()
                if t: tm[r["email"]] = t
        print(f"Teachers: {len(tm)}")

        rm = {}
        for r in rows(csv_dir/"rooms.csv"):
            room = (await db.execute(select(Room).where(Room.room_code==r["room_code"]))).scalar_one_or_none()
            if not room:
                room = Room(room_code=r["room_code"], building=r["building"] or "Main",
                            floor=int(r["floor"]) if r["floor"] else None,
                            capacity=int(r["capacity"]),
                            room_type=RoomType(r["room_type"]))
                db.add(room); await db.flush()
            rm[r["room_code"]] = room
        print(f"Rooms: {len(rm)}")

        slm = {}
        for r in rows(csv_dir/"time_slots.csv"):
            wd = WeekDay(r["day"]); sn = int(r["slot_number"])
            s = (await db.execute(select(TimeSlot).where(
                TimeSlot.day==wd, TimeSlot.slot_number==sn))).scalar_one_or_none()
            if not s:
                s = TimeSlot(day=wd, slot_number=sn,
                             start_time=pt(r["start_time"]),
                             end_time=pt(r["end_time"]), is_break=False)
                db.add(s); await db.flush()
            slm[(r["day"], sn)] = s
        print(f"Time slots: {len(slm)}")

        om = {}
        for r in rows(csv_dir/"course_offerings.csv"):
            c = cm.get(r["course_code"]); s = sm.get(r["section_name"])
            t = tm.get(r["teacher_email"]) if r["teacher_email"] else None
            if not (c and s): continue
            o = (await db.execute(select(CourseOffering).where(
                CourseOffering.course_id==c.id, CourseOffering.section_id==s.id,
                CourseOffering.academic_term_id==term.id))).scalar_one_or_none()
            if not o:
                o = CourseOffering(course_id=c.id, section_id=s.id,
                                   academic_term_id=term.id,
                                   teacher_id=t.id if t else None,
                                   required_lecture_hours=int(r["required_lecture_hours"]),
                                   required_lab_hours=int(r["required_lab_hours"]))
                db.add(o); await db.flush()
            om[(r["course_code"], r["section_name"])] = o
        print(f"Offerings: {len(om)}")

        tt = (await db.execute(select(Timetable).where(Timetable.name=="HISTORICAL Fall 2026"))).scalar_one_or_none()
        if not tt:
            tt = Timetable(academic_term_id=term.id, name="HISTORICAL Fall 2026",
                           version=1, algorithm_name="HISTORICAL",
                           hard_violations=0, soft_penalty=0.0, status="APPROVED")
            db.add(tt); await db.flush()
            print(f"Timetable: {tt.name}")
        else:
            print(f"Timetable exists: {tt.name} (id {tt.id})")

        # Dedup (room, slot) to respect uq_room_slot_per_timetable
        used_room_slot = set()
        ins = 0
        skip_conflict = 0
        skip_missing = 0
        for r in rows(csv_dir/"historical_timetable.csv"):
            o = om.get((r["course_code"], r["section_name"]))
            room = rm.get(r["room_code"])
            if not (o and room): skip_missing += 1; continue
            slot = next((s for (d,sn),s in slm.items()
                         if d==r["day"] and s.start_time.strftime("%H:%M")==r["start_time"]), None)
            if not slot: skip_missing += 1; continue

            key = (room.id, slot.id)
            if key in used_room_slot:
                skip_conflict += 1
                continue
            used_room_slot.add(key)

            db.add(TimetableEntry(timetable_id=tt.id, course_offering_id=o.id,
                                  room_id=room.id, time_slot_id=slot.id,
                                  session_type=r["session_type"]))
            ins += 1

        await db.commit()
        print(f"\nInserted {ins} entries into '{tt.name}'")
        print(f"Skipped (missing lookup): {skip_missing}")
        print(f"Skipped (room-slot conflict in source data): {skip_conflict}")
        print(f"\nTimetable id: {tt.id}")


if __name__ == "__main__":
    d = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent.parent.parent / "datasets" / "historical"
    asyncio.run(run(d))
