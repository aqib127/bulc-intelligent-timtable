"""
Parse the real Fall 2026 BULC timetable Excel into seed files + DB entities.

Reads a workbook with sheets named after programs (BSCS, BSIT, BSAI, MSAI,
PHD CS) and produces deduplicated CSVs plus a JSON dump of the actual
schedule. Optionally seeds the PostgreSQL database with the extracted
entities.

Usage:
    python -m scripts.import_real_timetable --xlsx "Finalize Timetable Fall 2026(2).xlsx"
    python -m scripts.import_real_timetable --xlsx "..." --seed          # also seed DB
    python -m scripts.import_real_timetable --xlsx "..." --seed --wipe   # replace existing data
    python -m scripts.import_real_timetable --xlsx "..." --dry-run       # parse only, no writes
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

try:
    from openpyxl import load_workbook
except ImportError:
    print("ERROR: openpyxl required. Install: pip install openpyxl")
    sys.exit(1)

OUT_DIR = Path("datasets/processed")
OUT_DIR.mkdir(parents=True, exist_ok=True)

DAY_NAMES = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"]

# Per-sheet column layouts (0-indexed column numbers).
# `None` for type_col means infer from course-code prefix.
SHEET_CONFIGS = {
    "BSCS":   dict(code_col=0, title_col=1, credit_col=3, teacher_col=4,
                   day_cols={"MONDAY": 5, "TUESDAY": 6, "WEDNESDAY": 7, "THURSDAY": 8, "FRIDAY": 9},
                   type_col=10),
    "BSIT":   dict(code_col=1, title_col=2, credit_col=4, teacher_col=5,
                   day_cols={"MONDAY": 7, "TUESDAY": 8, "WEDNESDAY": 9, "THURSDAY": 10, "FRIDAY": 11},
                   type_col=6),
    "BSAI":   dict(code_col=0, title_col=1, credit_col=3, teacher_col=4,
                   day_cols={"MONDAY": 6, "TUESDAY": 7, "WEDNESDAY": 8, "THURSDAY": 9, "FRIDAY": 10},
                   type_col=5),
    "MSAI":   dict(code_col=0, title_col=1, credit_col=3, teacher_col=4,
                   day_cols={"MONDAY": 5, "TUESDAY": 6, "WEDNESDAY": 7, "THURSDAY": 8, "FRIDAY": 9},
                   type_col=None),
    "PHD CS": dict(code_col=0, title_col=1, credit_col=3, teacher_col=4,
                   day_cols={"MONDAY": 5, "TUESDAY": 6, "WEDNESDAY": 7, "THURSDAY": 8, "FRIDAY": 9},
                   type_col=None),
}

TIMESLOT_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[-–]+\s*(\d{1,2}):(\d{2})\s*\(([^)]+)\)")
SECTION_RE = re.compile(r"Semester[\s\-]+(\d+)\s*([A-Z])?")
INTAKE_RE = re.compile(r"(Fall|Spring)\s+(\d{4})", re.IGNORECASE)
COURSE_CODE_RE = re.compile(r"^[A-Z]{2,4}[\s\-]?\d{3}$")


# ---------------------------------------------------------------------------
# String cleaners
# ---------------------------------------------------------------------------
def clean_teacher_name(raw) -> str | None:
    if not raw:
        return None
    s = str(raw).strip()
    s = re.sub(r"^ODL\s*/\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\([^)]*\)\s*", " ", s)
    s = re.sub(r"\s+(PFM|VFM|IPFP|RVM|NEW)\b.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" -/")
    return s or None


def name_to_email_base(name: str) -> str:
    s = name.lower()
    s = re.sub(r"^(mr|mrs|ms|miss|dr|prof)\.?\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", ".", s)
    s = re.sub(r"\.+", ".", s).strip(".")
    return s or "teacher"


def normalize_course_code(code) -> str:
    s = str(code).upper().strip()
    s = re.sub(r"[\s\-]+", " ", s)
    return s.strip()


def code_key(code: str) -> str:
    """Stable dedup key: 'CSC 114', 'CSC-114' → 'CSC114'."""
    return re.sub(r"\s+", "", code.upper())


def infer_type(code: str, title: str, type_col_val) -> str:
    if type_col_val:
        t = str(type_col_val).strip().upper()
        if t == "LAB" or " LAB" in title.upper():
            return "LAB"
        if t == "COURSE":
            return "LECTURE"
        if t == "PROJECT":
            return "LECTURE"
    # Fallback: lab codes start with a 3-letter prefix ending in L,
    # or contain 'LAB' in the title.
    m = re.match(r"^[A-Z]{2}([L])[\s\-]?\d{3}", code.upper())
    if m or " LAB" in title.upper():
        return "LAB"
    return "LECTURE"


def parse_section_header(text: str) -> dict | None:
    if not text:
        return None
    m = SECTION_RE.search(str(text))
    if not m:
        return None
    semester = int(m.group(1))
    letter = (m.group(2) or "").upper()
    intake_m = INTAKE_RE.search(str(text))
    if intake_m:
        intake_season = intake_m.group(1).upper()
        intake_year = int(intake_m.group(2))
    else:
        intake_season = "FALL"
        intake_year = 2026
    return {
        "semester": semester,
        "letter": letter,
        "intake_season": intake_season,
        "intake_year": intake_year,
    }


def extract_timeslot(cell_value) -> tuple[str, str, str] | None:
    if not cell_value:
        return None
    m = TIMESLOT_RE.search(str(cell_value))
    if not m:
        return None
    h1, m1, h2, m2, room = m.groups()
    start = f"{int(h1):02d}:{m1}"
    end = f"{int(h2):02d}:{m2}"
    return start, end, room.strip()


def program_from_sheet(sheet_name: str) -> str:
    s = sheet_name.upper().replace(" ", "")
    if s in ("BSCS", "BSIT", "BSAI", "MSAI"):
        return s
    if s in ("PHDCS", "PHD-CS"):
        return "PHD-CS"
    return s


# ---------------------------------------------------------------------------
# Excel parsing
# ---------------------------------------------------------------------------
def parse_sheet(wb, sheet_name: str) -> list[dict]:
    """Return a flat list of course-row records from one sheet."""
    cfg = SHEET_CONFIGS.get(sheet_name)
    if cfg is None:
        print(f"  [skip] unknown sheet '{sheet_name}'")
        return []

    ws = wb[sheet_name]
    program = program_from_sheet(sheet_name)
    records: list[dict] = []
    current_section: dict | None = None

    for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
        if row is None:
            continue
        cells = list(row)
        if all(c is None or str(c).strip() == "" for c in cells):
            continue

        # Detect section header (any cell containing "Semester")
        for c in cells:
            if c and isinstance(c, str) and "Semester" in c:
                parsed = parse_section_header(c)
                if parsed:
                    current_section = {**parsed, "program": program}
                break

        if current_section is None:
            continue

        # Detect course row
        code_raw = cells[cfg["code_col"]] if len(cells) > cfg["code_col"] else None
        if not code_raw:
            continue
        code_str = str(code_raw).strip()
        if not COURSE_CODE_RE.match(code_str):
            continue

        title = (cells[cfg["title_col"]] or "").strip() if len(cells) > cfg["title_col"] else ""
        credit_raw = cells[cfg["credit_col"]] if len(cells) > cfg["credit_col"] else 0
        try:
            credit = int(float(credit_raw or 0))
        except (TypeError, ValueError):
            credit = 0

        teacher = clean_teacher_name(
            cells[cfg["teacher_col"]] if len(cells) > cfg["teacher_col"] else None
        )

        type_val = None
        if cfg["type_col"] is not None and len(cells) > cfg["type_col"]:
            type_val = cells[cfg["type_col"]]

        slots = {}
        for day, col in cfg["day_cols"].items():
            if len(cells) <= col:
                continue
            parsed = extract_timeslot(cells[col])
            if parsed:
                slots[day] = parsed

        records.append({
            "sheet": sheet_name,
            "program": program,
            "section": current_section,
            "code": normalize_course_code(code_str),
            "title": title,
            "credit_hours": credit,
            "teacher": teacher,
            "type": infer_type(code_str, title, type_val),
            "slots": slots,
        })
    return records


# ---------------------------------------------------------------------------
# Deduplication into entities
# ---------------------------------------------------------------------------
def collect_entities(all_records: list[dict]) -> dict:
    programs = {}
    sections = {}
    courses = {}
    teachers = {}
    rooms = {}

    for rec in all_records:
        prog = rec["program"]
        programs.setdefault(prog, {
            "code": prog,
            "name": {
                "BSCS": "Bachelor of Science in Computer Science",
                "BSIT": "Bachelor of Science in Information Technology",
                "BSAI": "Bachelor of Science in Artificial Intelligence",
                "MSAI": "Master of Science in Artificial Intelligence",
                "PHD-CS": "PhD in Computer Science",
            }.get(prog, prog),
            "department_code": "CS",
        })

        sec = rec["section"]
        sec_key = f"{prog}-{sec['semester']}{sec['letter']}"
        sections.setdefault(sec_key, {
            "name": sec_key,
            "program_code": prog,
            "semester_number": sec["semester"],
            "batch_year": sec["intake_year"],
            "student_strength": 50,
        })

        ckey = code_key(rec["code"])
        courses.setdefault(ckey, {
            "code": rec["code"],
            "title": rec["title"],
            "credit_hours": rec["credit_hours"],
            "type": rec["type"],
        })

        if rec["teacher"]:
            t = rec["teacher"]
            teachers.setdefault(t, {"full_name": t})

        for _, (start, end, room) in rec["slots"].items():
            if room and room.lower() != "online":
                is_lab = re.search(r"(^|[-\s])L$|LAB|NW-L|E-L|SL\d|PL\d", room.upper()) is not None
                rooms.setdefault(room, {
                    "room_code": room,
                    "type": "LABORATORY" if is_lab else "LECTURE_HALL",
                    "capacity": 35 if is_lab else 60,
                    "building": "Main Block",
                })

    return {
        "programs": programs,
        "sections": sections,
        "courses": courses,
        "teachers": teachers,
        "rooms": rooms,
        "records": all_records,
    }


# ---------------------------------------------------------------------------
# CSV writers
# ---------------------------------------------------------------------------
def write_csvs(entities: dict) -> None:
    # departments
    with (OUT_DIR / "real_departments.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "code", "description"])
        w.writerow(["Computer Science", "CS", "Computer Science department at BULC"])

    # programs
    with (OUT_DIR / "real_programs.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["department_code", "code", "name"])
        for p in entities["programs"].values():
            w.writerow([p["department_code"], p["code"], p["name"]])

    # sections
    with (OUT_DIR / "real_sections.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["program_code", "name", "semester_number", "batch_year", "student_strength"])
        for s in entities["sections"].values():
            w.writerow([s["program_code"], s["name"], s["semester_number"],
                        s["batch_year"], s["student_strength"]])

    # courses
    with (OUT_DIR / "real_courses.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["department_code", "code", "title", "credit_hours", "course_type"])
        for c in entities["courses"].values():
            w.writerow(["CS", c["code"], c["title"], c["credit_hours"], c["type"]])

    # teachers
    with (OUT_DIR / "real_teachers.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["department_code", "full_name", "email", "employee_code", "designation"])
        for i, t in enumerate(sorted(entities["teachers"].values(), key=lambda x: x["full_name"]), 1):
            email = f"{name_to_email_base(t['full_name'])}@bulc.edu.pk"
            w.writerow(["CS", t["full_name"], email, f"T-{i:03d}", "Lecturer"])

    # rooms
    with (OUT_DIR / "real_rooms.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["room_code", "building", "floor", "capacity", "room_type"])
        for r in sorted(entities["rooms"].values(), key=lambda x: x["room_code"]):
            w.writerow([r["room_code"], r["building"], 1, r["capacity"], r["type"]])

    # offerings (course × section, deduped by course+section)
    seen = set()
    with (OUT_DIR / "real_offerings.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["course_code", "section_name", "teacher_name", "session_type"])
        for rec in entities["records"]:
            sec_key = f"{rec['program']}-{rec['section']['semester']}{rec['section']['letter']}"
            key = (code_key(rec["code"]), sec_key)
            if key in seen:
                continue
            seen.add(key)
            w.writerow([rec["code"], sec_key, rec["teacher"] or "", rec["type"]])


# ---------------------------------------------------------------------------
# Historical timetable JSON
# ---------------------------------------------------------------------------
def write_historical_json(entities: dict) -> None:
    flat = []
    for rec in entities["records"]:
        sec_key = f"{rec['program']}-{rec['section']['semester']}{rec['section']['letter']}"
        for day, (start, end, room) in rec["slots"].items():
            flat.append({
                "program": rec["program"],
                "section": sec_key,
                "course_code": rec["code"],
                "course_title": rec["title"],
                "course_type": rec["type"],
                "credit_hours": rec["credit_hours"],
                "teacher": rec["teacher"],
                "day": day,
                "start_time": start,
                "end_time": end,
                "room": room,
            })
    doc = {
        "source": "Finalize Timetable Fall 2026(2).xlsx",
        "imported_at": datetime.utcnow().isoformat() + "Z",
        "entry_count": len(flat),
        "entries": flat,
    }
    (OUT_DIR / "real_timetable.json").write_text(json.dumps(doc, indent=2))

    with (OUT_DIR / "real_timetable_flat.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(flat[0].keys()) if flat else ["empty"])
        w.writeheader()
        for row in flat:
            w.writerow(row)


# ---------------------------------------------------------------------------
# Summary printer
# ---------------------------------------------------------------------------
def print_summary(entities: dict) -> None:
    print("\n=== Extracted entities ===")
    print(f"  Programs     : {len(entities['programs'])}  "
          f"({', '.join(sorted(entities['programs']))})")
    print(f"  Sections     : {len(entities['sections'])}")
    print(f"  Courses      : {len(entities['courses'])}")
    print(f"  Teachers     : {len(entities['teachers'])}")
    print(f"  Rooms        : {len(entities['rooms'])}")
    print(f"  Offerings    : "
          f"{len({(code_key(r['code']), r['program'] + str(r['section']['semester']) + r['section']['letter']) for r in entities['records']})}")
    print(f"  Timetable rows: {sum(len(r['slots']) for r in entities['records'])}")
    print(f"\nOutput directory: {OUT_DIR.resolve()}")
    for p in sorted(OUT_DIR.glob("real_*.csv")) + list(OUT_DIR.glob("real_*.json")):
        print(f"  ✓ {p.name}")


# ---------------------------------------------------------------------------
# Optional DB seeding
# ---------------------------------------------------------------------------
async def seed_db(entities: dict, wipe: bool) -> None:
    from sqlalchemy import select, delete
    from app.db.session import AsyncSessionLocal
    from app.models.academic import (
        AcademicTerm, Course, Department, Program, Section,
    )
    from app.models.resources import (
        Room, RoomType, Teacher, User, UserRole,
    )
    from app.models.scheduling import CourseOffering
    from app.services.auth_service import hash_password

    async with AsyncSessionLocal() as db:
        if wipe:
            print("\nWiping scheduling data …")
            await db.execute(delete(CourseOffering))
            await db.execute(delete(Section))
            await db.execute(delete(Program))
            await db.execute(delete(Course))
            await db.execute(delete(Room))
            await db.execute(delete(Teacher))
            await db.execute(delete(Department))
            await db.commit()

        # Department
        dept = (await db.execute(
            select(Department).where(Department.code == "CS")
        )).scalar_one_or_none()
        if dept is None:
            dept = Department(name="Computer Science", code="CS",
                              description="CS department at BULC")
            db.add(dept)
            await db.flush()

        # Term
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one_or_none()
        if term is None:
            term = AcademicTerm(name="Fall 2026", academic_year="2026-2027",
                                semester_type="FALL", is_active=True)
            db.add(term)
            await db.flush()

        # Programs
        program_map: dict[str, Program] = {}
        for p in entities["programs"].values():
            existing = (await db.execute(
                select(Program).where(Program.code == p["code"])
            )).scalar_one_or_none()
            if existing:
                program_map[p["code"]] = existing
                continue
            obj = Program(department_id=dept.id, name=p["name"], code=p["code"],
                          degree_level="Undergraduate", duration_semesters=8)
            db.add(obj)
            await db.flush()
            program_map[p["code"]] = obj

        # Sections
        section_map: dict[str, Section] = {}
        for s in entities["sections"].values():
            prog = program_map.get(s["program_code"])
            if prog is None:
                continue
            existing = (await db.execute(
                select(Section).where(Section.program_id == prog.id,
                                      Section.academic_term_id == term.id,
                                      Section.name == s["name"])
            )).scalar_one_or_none()
            if existing:
                section_map[s["name"]] = existing
                continue
            obj = Section(program_id=prog.id, academic_term_id=term.id,
                          name=s["name"], batch_year=s["batch_year"],
                          semester_number=s["semester_number"],
                          student_strength=s["student_strength"])
            db.add(obj)
            await db.flush()
            section_map[s["name"]] = obj

        # Courses
        course_map: dict[str, Course] = {}
        for c in entities["courses"].values():
            existing = (await db.execute(
                select(Course).where(Course.department_id == dept.id,
                                     Course.code == c["code"])
            )).scalar_one_or_none()
            if existing:
                course_map[c["code"]] = existing
                continue
            is_lab = c["type"] == "LAB"
            obj = Course(department_id=dept.id, code=c["code"], title=c["title"],
                        credit_hours=max(c["credit_hours"], 1),
                        lecture_hours=0 if is_lab else c["credit_hours"],
                        lab_hours=c["credit_hours"] if is_lab else 0,
                        course_type=c["type"])
            db.add(obj)
            await db.flush()
            course_map[c["code"]] = obj

        # Rooms
        for r in entities["rooms"].values():
            existing = (await db.execute(
                select(Room).where(Room.room_code == r["room_code"])
            )).scalar_one_or_none()
            if existing:
                continue
            db.add(Room(room_code=r["room_code"], building=r["building"],
                        floor=1, capacity=r["capacity"],
                        room_type=RoomType(r["type"])))

        # Teachers (User + Teacher)
        default_pwd = hash_password("Teacher@123456")
        teacher_map: dict[str, Teacher] = {}
        emails: set[str] = set()
        for t in entities["teachers"].values():
            base = name_to_email_base(t["full_name"])
            email = f"{base}@bulc.edu.pk"
            n = 1
            while email in emails:
                email = f"{base}{n}@bulc.edu.pk"
                n += 1
            emails.add(email)

            existing = (await db.execute(
                select(Teacher).where(Teacher.employee_code == t["full_name"])
            )).scalar_one_or_none()
            if existing:
                teacher_map[t["full_name"]] = existing
                continue
            u = User(full_name=t["full_name"], email=email,
                     hashed_password=default_pwd, role=UserRole.TEACHER,
                     is_active=True)
            db.add(u)
            await db.flush()
            obj = Teacher(user_id=u.id, department_id=dept.id,
                          employee_code=t["full_name"],
                          designation="Lecturer", employment_type="FULL_TIME",
                          max_weekly_hours=18)
            db.add(obj)
            await db.flush()
            teacher_map[t["full_name"]] = obj

        # Course offerings
        seen = set()
        for rec in entities["records"]:
            sec_key = f"{rec['program']}-{rec['section']['semester']}{rec['section']['letter']}"
            sec = section_map.get(sec_key)
            crs = course_map.get(rec["code"])
            if not sec or not crs:
                continue
            key = (crs.id, sec.id)
            if key in seen:
                continue
            seen.add(key)
            teacher = teacher_map.get(rec["teacher"]) if rec["teacher"] else None
            is_lab = rec["type"] == "LAB"
            db.add(CourseOffering(
                course_id=crs.id, section_id=sec.id, academic_term_id=term.id,
                teacher_id=teacher.id if teacher else None,
                required_lecture_hours=0 if is_lab else rec["credit_hours"],
                required_lab_hours=rec["credit_hours"] if is_lab else 0,
            ))

        await db.commit()
        print(f"\n✓ DB seeded: {len(program_map)} programs, "
              f"{len(section_map)} sections, {len(course_map)} courses, "
              f"{len(teacher_map)} teachers, {len(entities['rooms'])} rooms")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--xlsx", required=True, help="Path to the Excel workbook")
    p.add_argument("--seed", action="store_true",
                   help="Also seed the PostgreSQL database")
    p.add_argument("--wipe", action="store_true",
                   help="Delete existing scheduling data before seeding")
    p.add_argument("--dry-run", action="store_true",
                   help="Parse only, write nothing")
    args = p.parse_args()

    path = Path(args.xlsx)
    if not path.exists():
        print(f"File not found: {path}")
        sys.exit(1)

    print(f"Reading {path.name} …")
    wb = load_workbook(path, data_only=True)

    all_records: list[dict] = []
    for sheet_name in wb.sheetnames:
        n = len(parse_sheet(wb, sheet_name))
        if n:
            print(f"  {sheet_name:10} → {n} course rows")
            all_records.extend(parse_sheet(wb, sheet_name))

    print(f"\nTotal parsed rows: {len(all_records)}")
    entities = collect_entities(all_records)
    print_summary(entities)

    if args.dry_run:
        print("\nDry run — no files written, no DB touched.")
        return

    write_csvs(entities)
    write_historical_json(entities)
    print(f"\n✓ Wrote CSV + JSON files to {OUT_DIR.resolve()}/")

    if args.seed:
        asyncio.run(seed_db(entities, wipe=args.wipe))
    else:
        print("\nTo seed the DB: re-run with --seed  (add --wipe to replace existing)")


if __name__ == "__main__":
    main()