import { useMemo, useRef, useState } from "react";
import { CheckCircle2, Download, FileUp, Loader2, Upload, XCircle } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";

type EntityKey = "departments" | "courses" | "rooms" | "teacher_availability";

interface EntityDef {
  key: EntityKey;
  label: string;
  endpoint: string;
  templateHeaders: string[];
  sampleRow: Record<string, string>;
  requiredFields: string[];
  bulkPayload?: (rows: Record<string, string>[]) => unknown;
}

const ENTITIES: Record<EntityKey, EntityDef> = {
  departments: {
    key: "departments",
    label: "Departments",
    endpoint: "/departments",
    templateHeaders: ["name", "code", "description"],
    sampleRow: { name: "Information Technology", code: "IT", description: "IT department" },
    requiredFields: ["name", "code"],
  },
  courses: {
    key: "courses",
    label: "Courses",
    endpoint: "/courses",
    templateHeaders: ["department_id", "code", "title", "credit_hours", "lecture_hours", "lab_hours", "course_type"],
    sampleRow: {
      department_id: "1", code: "CS-999", title: "Sample Course",
      credit_hours: "3", lecture_hours: "3", lab_hours: "0",
      course_type: "LECTURE",
    },
    requiredFields: ["department_id", "code", "title", "credit_hours", "course_type"],
  },
  rooms: {
    key: "rooms",
    label: "Rooms",
    endpoint: "/rooms",
    templateHeaders: ["room_code", "building", "floor", "capacity", "room_type"],
    sampleRow: {
      room_code: "LH-99", building: "Main Block", floor: "1",
      capacity: "60", room_type: "LECTURE_HALL",
    },
    requiredFields: ["room_code", "building", "capacity", "room_type"],
  },
  teacher_availability: {
    key: "teacher_availability",
    label: "Teacher Availability",
    endpoint: "/teacher-availability/bulk-import",
    templateHeaders: ["teacher_email", "day", "slot_number", "status", "preference_weight"],
    sampleRow: {
      teacher_email: "teacher001@bulc.edu.pk",
      day: "MONDAY",
      slot_number: "1",
      status: "AVAILABLE",
      preference_weight: "0",
    },
    requiredFields: ["teacher_email", "day", "slot_number", "status"],
    bulkPayload: (rows) => ({
      replace_existing: true,
      entries: rows.map((r) => ({
        teacher_email: r.teacher_email,
        day: r.day.toUpperCase(),
        slot_number: Number(r.slot_number),
        status: r.status.toUpperCase(),
        preference_weight: Number(r.preference_weight || 0),
      })),
    }),
  },
};

interface PreviewRow {
  raw: Record<string, string>;
  status: "valid" | "error" | "done";
  message: string;
}

function parseCSV(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; }
        else { inQuotes = false; }
      } else field += c;
    } else {
      if (c === '"') inQuotes = true;
      else if (c === ",") { row.push(field); field = ""; }
      else if (c === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
      else if (c !== "\r") field += c;
    }
  }
  if (field || row.length) { row.push(field); rows.push(row); }
  return rows.filter((r) => r.some((v) => v.trim() !== ""));
}

function downloadCSV(filename: string, header: string[], sample: Record<string, string>) {
  const headerLine = header.join(",");
  const sampleLine = header.map((h) => {
    const v = sample[h] ?? "";
    return v.includes(",") ? `"${v}"` : v;
  }).join(",");
  const blob = new Blob([headerLine + "\n" + sampleLine + "\n"], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function buildPayload(entityKey: EntityKey, raw: Record<string, string>): Record<string, unknown> {
  if (entityKey === "departments") {
    return { name: raw.name, code: raw.code, description: raw.description || null };
  }
  if (entityKey === "courses") {
    return {
      department_id: Number(raw.department_id),
      code: raw.code,
      title: raw.title,
      credit_hours: Number(raw.credit_hours || 3),
      lecture_hours: Number(raw.lecture_hours || 3),
      lab_hours: Number(raw.lab_hours || 0),
      course_type: raw.course_type || "LECTURE",
    };
  }
  return {
    room_code: raw.room_code,
    building: raw.building,
    floor: raw.floor ? Number(raw.floor) : null,
    capacity: Number(raw.capacity),
    room_type: raw.room_type || "LECTURE_HALL",
  };
}

export default function DataImport() {
  const [entityKey, setEntityKey] = useState<EntityKey>("departments");
  const [rows, setRows] = useState<PreviewRow[]>([]);
  const [error, setError] = useState("");
  const [committing, setCommitting] = useState(false);
  const [report, setReport] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const entity = ENTITIES[entityKey];
  const validCount = useMemo(() => rows.filter((r) => r.status === "valid").length, [rows]);
  const doneCount = useMemo(() => rows.filter((r) => r.status === "done").length, [rows]);

  const resetState = () => {
    setRows([]); setError(""); setReport("");
    if (fileRef.current) fileRef.current.value = "";
  };

  const onEntityChange = (k: EntityKey) => { setEntityKey(k); resetState(); };

  const onFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(""); setReport("");
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const text = await f.text();
      const parsed = parseCSV(text);
      if (parsed.length < 2) { setError("CSV must contain a header row and at least one data row."); return; }
      const header = parsed[0].map((h) => h.trim());
      const missing = entity.requiredFields.filter((r) => !header.includes(r));
      if (missing.length > 0) { setError(`Missing required column(s): ${missing.join(", ")}`); return; }

      const previews: PreviewRow[] = [];
      for (let i = 1; i < parsed.length; i++) {
        const cells = parsed[i];
        const rowObj: Record<string, string> = {};
        header.forEach((h, idx) => { rowObj[h] = (cells[idx] ?? "").trim(); });
        const errs: string[] = [];
        for (const req of entity.requiredFields) if (!rowObj[req]) errs.push(`missing ${req}`);

        if (entityKey === "teacher_availability") {
          if (rowObj.day && !["MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY"].includes(rowObj.day.toUpperCase()))
            errs.push("invalid day");
          if (rowObj.status && !["AVAILABLE","UNAVAILABLE","PREFERRED"].includes(rowObj.status.toUpperCase()))
            errs.push("invalid status");
          if (rowObj.slot_number && (isNaN(Number(rowObj.slot_number)) || Number(rowObj.slot_number) < 1))
            errs.push("slot_number must be positive integer");
        }
        if (entityKey === "courses" || entityKey === "rooms") {
          if (rowObj.department_id && isNaN(Number(rowObj.department_id))) errs.push("department_id must be numeric");
          if (rowObj.capacity && isNaN(Number(rowObj.capacity))) errs.push("capacity must be numeric");
          if (rowObj.credit_hours && isNaN(Number(rowObj.credit_hours))) errs.push("credit_hours must be numeric");
        }
        previews.push({ raw: rowObj, status: errs.length ? "error" : "valid", message: errs.join("; ") || "OK" });
      }
      setRows(previews);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  const commit = async () => {
    setCommitting(true); setReport("");
    const valid = rows.filter((r) => r.status === "valid");
    if (valid.length === 0) { setCommitting(false); return; }

    if (entity.bulkPayload) {
      try {
        const res = await api.post(entity.endpoint, entity.bulkPayload(valid.map((r) => r.raw)));
        const d = res.data as { processed: number; upserted: number; skipped_teacher: number; skipped_slot: number };
        setRows((prev) => prev.map((r) => r.status === "valid" ? { ...r, status: "done", message: "Imported" } : r));
        setReport(`Upserted ${d.upserted} of ${d.processed} · skipped ${d.skipped_teacher} teacher · skipped ${d.skipped_slot} slot`);
      } catch (err) {
        setReport(`Bulk import failed: ${apiErrorMessage(err)}`);
      } finally {
        setCommitting(false);
      }
      return;
    }

    let ok = 0, failed = 0;
    const updated = [...rows];
    for (let i = 0; i < updated.length; i++) {
      if (updated[i].status !== "valid") continue;
      try {
        await api.post(entity.endpoint, buildPayload(entityKey, updated[i].raw));
        updated[i] = { ...updated[i], status: "done", message: "Imported" };
        ok++;
      } catch (err) {
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || apiErrorMessage(err);
        updated[i] = { ...updated[i], status: "error", message: detail };
        failed++;
      }
      setRows([...updated]);
    }
    setReport(`Imported ${ok} row(s), ${failed} failed.`);
    setCommitting(false);
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Data Import Center</h1>
          <p className="muted">Upload CSVs for Departments, Courses, Rooms, or Teacher Availability.</p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}
      {report && <div className="alert error" style={{ background: "#e6f5ec", color: "#23854d" }}>{report}</div>}

      <section className="card">
        <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "flex-end" }}>
          <label style={{ flex: 1, minWidth: 200, marginBottom: 0 }}>
            <span>Entity type</span>
            <select value={entityKey} onChange={(e) => onEntityChange(e.target.value as EntityKey)}>
              {Object.values(ENTITIES).map((e) => (
                <option key={e.key} value={e.key}>{e.label}</option>
              ))}
            </select>
          </label>
          <button className="btn-ghost" onClick={() => downloadCSV(`${entity.key}_template.csv`, entity.templateHeaders, entity.sampleRow)}>
            <Download size={16} /> Template CSV
          </button>
          <button className="btn-primary" onClick={() => fileRef.current?.click()}>
            <FileUp size={16} /> Choose CSV
          </button>
          <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={onFile} style={{ display: "none" }} />
          {rows.length > 0 && (
            <button className="btn-primary" disabled={validCount === 0 || committing} onClick={commit}>
              {committing ? <Loader2 size={16} className="spin" /> : <Upload size={16} />}
              {" "}Commit {validCount} row(s)
            </button>
          )}
        </div>
      </section>

      {rows.length > 0 && (
        <section className="card">
          <div className="card-header">
            <h2>Preview ({rows.length} row{rows.length !== 1 ? "s" : ""})</h2>
            <span className="muted">
              {validCount} valid · {doneCount} imported · {rows.length - validCount - doneCount} error
            </span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>#</th>
                {entity.templateHeaders.map((h) => <th key={h}>{h}</th>)}
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="muted">{i + 1}</td>
                  {entity.templateHeaders.map((h) => <td key={h}>{r.raw[h] ?? ""}</td>)}
                  <td>
                    {r.status === "valid" && <span className="pill good"><CheckCircle2 size={12} /> ready</span>}
                    {r.status === "done" && <span className="pill good"><CheckCircle2 size={12} /> imported</span>}
                    {r.status === "error" && <span className="pill bad"><XCircle size={12} /> {r.message}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="card">
        <h2 style={{ fontSize: 15, marginBottom: 12 }}>Expected columns — {entity.label}</h2>
        <table className="table">
          <thead><tr><th>Column</th><th>Required</th><th>Sample</th></tr></thead>
          <tbody>
            {entity.templateHeaders.map((h) => (
              <tr key={h}>
                <td><code>{h}</code></td>
                <td>{entity.requiredFields.includes(h) ? "yes" : "no"}</td>
                <td className="muted">{entity.sampleRow[h] ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {entityKey === "teacher_availability" && (
          <p className="muted" style={{ marginTop: 12, fontSize: 13 }}>
            <strong>Note:</strong> one row per (teacher, day, slot). Rows with the same teacher are
            replaced as a batch — uploading a new CSV wipes and re-inserts that teacher's availability.
          </p>
        )}
      </section>
    </div>
  );
}