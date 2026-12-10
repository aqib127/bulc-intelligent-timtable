"""Parse BULC historical Excel → normalized CSVs."""
import csv, re, sys
from pathlib import Path
from openpyxl import load_workbook

SLOTS = [(1,"08:30","09:25"),(2,"09:30","10:25"),(3,"10:30","11:25"),
         (4,"11:30","12:25"),(5,"12:30","13:25"),(6,"13:30","14:25"),
         (7,"14:30","15:25"),(8,"15:30","16:25"),(9,"16:30","17:25"),
         (10,"18:00","19:00"),(11,"19:00","20:00"),(12,"20:00","21:00")]
DAYS = ["MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY"]
COURSE_RE = re.compile(r'^([A-Z]{2,4}[-\s]?\d{3,4})\b')
SEC_RE = re.compile(r'Semester[-\s]*(\d+)\s*([A-Z])?\s*(?:\(|$)', re.I)
TR_RE = re.compile(r'(\d{1,2}:\d{2})\s*-+\s*(\d{1,2}:\d{2})\s*\(\s*([^)\s]+)\s*\)')
PROG_MAP = {"BSCS":"BSCS","BSIT":"BSIT","BSAI":"BSAI","MSAI":"MSAI","PHD CS":"PHD-CS"}


def nt(s):
    h, m = map(int, s.split(":"))
    return ((h+12 if 1<=h<=7 else h) % 24, m)


def ts(t): return f"{t[0]:02d}:{t[1]:02d}"


def nn(raw):
    if not raw: return ""
    s = re.sub(r'\b(Mr|Ms|Mrs|Dr|Prof|Engr|MS)\b\.?\s*', '', raw, flags=re.I)
    return re.sub(r'\s+', ' ', s).strip()


def semail(name, taken):
    c = re.sub(r'[^a-zA-Z0-9 ]', '', name).lower().strip()
    p = c.split()
    b = p[0] if len(p)==1 else (f"{p[0]}.{p[-1]}" if p else "teacher")
    e = f"{b}@bulc.edu.pk"
    if e in taken:
        i=2
        while f"{b}{i}@bulc.edu.pk" in taken: i+=1
        e=f"{b}{i}@bulc.edu.pk"
    return e


def rtype(c):
    if not c or c.upper()=="ONLINE": return "MULTIPURPOSE"
    u=c.upper()
    if u.endswith("-L") or u.startswith(("PL","SL","EL","NW")): return "LABORATORY"
    return "LECTURE_HALL"


def parse_sheet(ws, prog):
    sec = None
    for row in ws.iter_rows(values_only=True):
        for cell in row:
            if cell and isinstance(cell,str):
                m = SEC_RE.search(cell)
                if m:
                    sem_num = int(m.group(1))
                    if sem_num > 0:
                        sec = f"{prog}-{sem_num}{(m.group(2) or 'A').upper()}"
                    else:
                        sec = None
                    break
        if not sec: continue
        code, ccol = None, None
        for i,cell in enumerate(row):
            if cell and isinstance(cell,str):
                m = COURSE_RE.match(cell.strip())
                if m and len(cell.strip())<=20:
                    code, ccol = cell.strip(), i
                    break
        if not code: continue
        title = ""
        for j in range(ccol+1, len(row)):
            if row[j] and isinstance(row[j],str) and row[j].strip():
                title = row[j].strip(); break
        if not title: continue
        cr = 0
        for j in range(ccol+1, min(ccol+6, len(row))):
            v = row[j]
            if isinstance(v,(int,float)): cr=int(v); break
            if isinstance(v,str):
                try: cr=int(float(v)); break
                except: pass
        teach = ""
        for j in range(ccol+3, min(ccol+10, len(row))):
            if row[j] and isinstance(row[j],str):
                c=row[j].strip()
                if re.search(r'\b(Mr|Ms|Mrs|Dr|Prof|ODL|MS)\b\.?', c, re.I):
                    teach=c; break
        cn = code.upper().replace(" ","")
        st = "LAB" if re.match(r'^[A-Z]{2}L\d', cn) else "LECTURE"
        for c in row:
            if c and isinstance(c,str):
                v=c.strip().lower()
                if v=="lab": st="LAB"
                elif v in ("course","project"): st="LECTURE"
        cells = sorted((j,c) for j,c in enumerate(row)
                       if c and isinstance(c,str) and TR_RE.search(c))
        entries = []
        for i,(_,c) in enumerate(cells[:5]):
            for m in TR_RE.finditer(c):
                entries.append((DAYS[i], m.group(1), m.group(2), m.group(3)))
        yield sec, {"code":code,"title":title,"credits":cr,
                    "teacher":teach,"session_type":st}, entries


def main(xlsx, out):
    wb = load_workbook(xlsx, data_only=True)
    print(f"Loaded: {xlsx}\nSheets: {wb.sheetnames}\n")
    secs, courses, teachs, rooms, offs, hist = set(), {}, set(), set(), {}, []
    for sh in wb.sheetnames:
        prog = PROG_MAP.get(sh)
        if not prog: print(f"Skip '{sh}'"); continue
        print(f"Parsing '{sh}' → {prog}")
        n=0
        for sec, c, entries in parse_sheet(wb[sh], prog):
            secs.add(sec)
            if c["code"] not in courses:
                courses[c["code"]] = c
            k = (c["code"], sec)
            if k not in offs:
                offs[k] = {"section":sec,"teacher":c["teacher"],
                           "is_lab":c["session_type"]=="LAB","credits":c["credits"]}
            if c["teacher"]: teachs.add(nn(c["teacher"]))
            for d,st,en,rm in entries:
                rooms.add(rm)
                hist.append({"section":sec,"day":d,"start":st,"end":en,"room":rm,
                             "code":c["code"],"teacher":c["teacher"],
                             "session_type":c["session_type"]})
                n+=1
        print(f"  → {n} sessions\n")

    out.mkdir(parents=True, exist_ok=True)
    w = lambda name, hdr, rows: (
        (lambda f: (csv.writer(f).writerow(hdr),
                    [csv.writer(f).writerow(r) for r in rows]))(
            open(out/name, "w", newline="")))

    w("departments.csv", ["name","code","description"],
      [["Computer Science","CS","BULC CS Department"]])
    w("programs.csv", ["department_code","code","name","degree_level","duration_semesters"],
      [["CS","BSCS","BS Computer Science","Undergraduate",8],
       ["CS","BSIT","BS Information Technology","Undergraduate",8],
       ["CS","BSAI","BS Artificial Intelligence","Undergraduate",8],
       ["CS","MSAI","MS Artificial Intelligence","Postgraduate",4],
       ["CS","PHD-CS","PhD Computer Science","PhD",6]])

    sec_rows = []
    for sec in sorted(secs):
        m = re.match(r'^(.+?)-(\d+)([A-Z])$', sec)
        if m:
            p, s, _ = m.groups(); s = int(s)
            sec_rows.append([p, sec, 2026-(s-1)//2, s, 50])
    w("sections.csv", ["program_code","name","batch_year","semester_number","student_strength"], sec_rows)

    cour_rows = []
    for code in sorted(courses):
        d = courses[code]; cr = d["credits"] or 3
        if d["session_type"]=="LAB": cour_rows.append(["CS",code,d["title"],cr,0,cr,"LAB"])
        else: cour_rows.append(["CS",code,d["title"],cr,cr,0,"LECTURE"])
    w("courses.csv", ["department_code","code","title","credit_hours","lecture_hours","lab_hours","course_type"], cour_rows)

    taken, teach_recs = set(), []
    for i, raw in enumerate(sorted(teachs), 1):
        if not raw: continue
        e = semail(raw, taken); taken.add(e)
        teach_recs.append([raw, e, f"H-{i:03d}", "CS", 18])
    w("teachers.csv", ["full_name","email","employee_code","department_code","max_weekly_hours"], teach_recs)
    email_by = {r[0]: r[1] for r in teach_recs}

    room_rows = []
    for r in sorted(rooms):
        if r.upper()=="ONLINE": room_rows.append(["ONLINE","Virtual","",999,"MULTIPURPOSE"])
        else:
            b = (r[0]+"-Block") if r and r[0].isalpha() else "Main"
            room_rows.append([r,b,1,50,rtype(r)])
    w("rooms.csv", ["room_code","building","floor","capacity","room_type"], room_rows)

    slot_rows = [[d,sid,ss,ee] for d in DAYS for sid,ss,ee in SLOTS]
    w("time_slots.csv", ["day","slot_number","start_time","end_time"], slot_rows)

    off_rows = []
    for (code,sec),o in sorted(offs.items()):
        e = email_by.get(nn(o["teacher"]), "")
        off_rows.append([code,sec,e,
                         o["credits"] if not o["is_lab"] else 0,
                         o["credits"] if o["is_lab"] else 0])
    w("course_offerings.csv", ["course_code","section_name","teacher_email","required_lecture_hours","required_lab_hours"], off_rows)

    hist_rows = []
    for h in hist:
        e = email_by.get(nn(h["teacher"]), "")
        hist_rows.append([h["section"],h["code"],e,h["day"],
                          ts(nt(h["start"])),ts(nt(h["end"])),
                          h["room"],h["session_type"]])
    w("historical_timetable.csv", ["section_name","course_code","teacher_email","day","start_time","end_time","room_code","session_type"], hist_rows)

    print(f"=== Summary ===")
    print(f"  Sections : {len(secs)}")
    print(f"  Courses  : {len(courses)}")
    print(f"  Teachers : {len(teach_recs)}")
    print(f"  Rooms    : {len(rooms)}")
    print(f"  Slots    : {len(SLOTS)*5}")
    print(f"  Offerings: {len(offs)}")
    print(f"  Sessions : {len(hist)}")


if __name__ == "__main__":
    xlsx = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent.parent.parent / "datasets" / "historical" / "Finalize Timetable Fall 2026(2).xlsx"
    if not xlsx.exists(): sys.exit(f"File not found: {xlsx}")
    main(xlsx, Path(__file__).resolve().parent.parent.parent / "datasets" / "historical")
