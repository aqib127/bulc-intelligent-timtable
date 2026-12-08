import { type FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, Calendar, Loader2, Plus, Sparkles, Users,
} from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type {
  AcademicTerm, GenerateResponse, GridEntry, TimetableGrid,
  TimetableSummary,
} from "../types/api";

const DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"];

interface DisplayBlock {
  offering_id: number;
  rowSpan: number;
  slot_number: number;
  day: string;
  course_code: string;
  course_title: string;
  section_name: string;
  teacher_name: string;
  room_code: string;
  session_type: string;
}

// Merge consecutive slots of the same offering into one block for display
function mergeBlocks(entries: GridEntry[], filter: string): DisplayBlock[] {
  const filtered = entries.filter((e) =>
    filter.startsWith("S:") ? e.section_name === filter.slice(2)
                            : e.teacher_name === filter.slice(2)
  );
  const keyed = new Map<string, GridEntry[]>();
  for (const e of filtered) {
    const key = `${e.offering_id}-${e.day}`;
    if (!keyed.has(key)) keyed.set(key, []);
    keyed.get(key)!.push(e);
  }
  const out: DisplayBlock[] = [];
  for (const group of keyed.values()) {
    group.sort((a, b) => a.slot_number - b.slot_number);
    out.push({
      offering_id: group[0].offering_id,
      rowSpan: group.length,
      slot_number: group[0].slot_number,
      day: group[0].day,
      course_code: group[0].course_code,
      course_title: group[0].course_title,
      section_name: group[0].section_name,
      teacher_name: group[0].teacher_name,
      room_code: group[0].room_code,
      session_type: group[0].session_type,
    });
  }
  return out;
}

export default function Schedules() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  if (id) return <ScheduleGrid timetableId={Number(id)} />;

  return <ScheduleList navigate={navigate} />;
}

function ScheduleList({ navigate }: { navigate: ReturnType<typeof useNavigate> }) {
  const [rows, setRows] = useState<TimetableSummary[]>([]);
  const [terms, setTerms] = useState<AcademicTerm[]>([]);
  const [error, setError] = useState("");
  const [showModal, setShowModal] = useState(false);

  const reload = async () => {
    try {
      const [a, b] = await Promise.all([
        api.get<TimetableSummary[]>("/scheduling/timetables"),
        api.get<AcademicTerm[]>("/academic-terms"),
      ]);
      setRows(a.data);
      setTerms(b.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  useEffect(() => { reload(); }, []);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Schedules</h1>
          <p className="muted">
            Generated timetables for the campus. Each run is versioned.
          </p>
        </div>
        <button className="btn-primary" onClick={() => setShowModal(true)}>
          <Plus size={16} /> Generate timetable
        </button>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="card">
        {rows.length === 0 ? (
          <p className="empty">
            No timetables yet. Click <strong>Generate timetable</strong> to run
            the scheduling engine.
          </p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Algorithm</th>
                <th>Version</th>
                <th>Violations</th>
                <th>Soft penalty</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link className="link" to={`/schedules/${r.id}`}>{r.name}</Link>
                  </td>
                  <td>{r.algorithm_name ?? "—"}</td>
                  <td>v{r.version}</td>
                  <td>
                    <span className={r.hard_violations === 0 ? "pill good" : "pill bad"}>
                      {r.hard_violations}
                    </span>
                  </td>
                  <td>{Math.round(r.soft_penalty)}</td>
                  <td className="muted">
                    {new Date(r.created_at).toLocaleString()}
                  </td>
                  <td>
                    <Link className="btn-ghost" to={`/schedules/${r.id}`}>
                      Open →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {showModal && (
        <GenerateModal
          terms={terms}
          onClose={() => setShowModal(false)}
          onGenerated={(resp) => {
            setShowModal(false);
            reload();
            if (resp) navigate(`/schedules/${resp.timetable_id}`);
          }}
        />
      )}
    </div>
  );
}

function GenerateModal({
  terms, onClose, onGenerated,
}: {
  terms: AcademicTerm[];
  onClose: () => void;
  onGenerated: (r: GenerateResponse | null) => void;
}) {
  const active = terms.find((t) => t.is_active) ?? terms[0];
  const [algorithm, setAlgorithm] = useState<"SA" | "GA">("SA");
  const [termId, setTermId] = useState<number>(active?.id ?? 1);
  const [iterations, setIterations] = useState(5000);
  const [generations, setGenerations] = useState(50);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<GenerateResponse | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        academic_term_id: termId,
        algorithm,
        name: `${algorithm} run ${new Date().toISOString().slice(0, 16).replace("T", " ")}`,
      };
      if (algorithm === "SA") body.iterations = iterations;
      else body.generations = generations;
      const r = await api.post<GenerateResponse>("/scheduling/generate", body);
      setResult(r.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={() => !busy && onClose()}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2><Sparkles size={20} /> Generate timetable</h2>
        <p className="muted">
          {algorithm === "SA"
            ? "Simulated Annealing — recommended for quality."
            : "Genetic Algorithm — recommended for stability."}
        </p>

        {result ? (
          <div className="result-panel">
            <div className="stat-row">
              <div><span className="muted">Hard violations</span><strong>{result.hard_violations}</strong></div>
              <div><span className="muted">Soft penalty</span><strong>{Math.round(result.soft_penalty)}</strong></div>
              <div><span className="muted">Runtime</span><strong>{result.runtime_s.toFixed(1)}s</strong></div>
              <div><span className="muted">Sessions</span><strong>{result.entries_count}</strong></div>
            </div>
            <button className="btn-primary" onClick={() => onGenerated(result)}>
              Open timetable →
            </button>
          </div>
        ) : busy ? (
          <div className="loading-block">
            <Loader2 className="spin" size={28} />
            <p>Running {algorithm}… this may take up to 30 seconds.</p>
          </div>
        ) : (
          <form onSubmit={submit}>
            <label>
              <span>Academic term</span>
              <select
                value={termId}
                onChange={(e) => setTermId(Number(e.target.value))}
              >
                {terms.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} — {t.academic_year}
                  </option>
                ))}
              </select>
            </label>

            <label>
              <span>Algorithm</span>
              <div className="segmented">
                <button type="button" className={algorithm === "SA" ? "active" : ""} onClick={() => setAlgorithm("SA")}>Simulated Annealing</button>
                <button type="button" className={algorithm === "GA" ? "active" : ""} onClick={() => setAlgorithm("GA")}>Genetic Algorithm</button>
              </div>
            </label>

            {algorithm === "SA" ? (
              <label>
                <span>Iterations</span>
                <input type="number" min={100} max={20000} step={100}
                  value={iterations}
                  onChange={(e) => setIterations(Number(e.target.value))} />
              </label>
            ) : (
              <label>
                <span>Generations</span>
                <input type="number" min={5} max={200}
                  value={generations}
                  onChange={(e) => setGenerations(Number(e.target.value))} />
              </label>
            )}

            {error && <div className="alert error">{error}</div>}

            <div className="modal-actions">
              <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
              <button type="submit" className="btn-primary">Run {algorithm}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

function ScheduleGrid({ timetableId }: { timetableId: number }) {
  const [grid, setGrid] = useState<TimetableGrid | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const r = await api.get<TimetableGrid>(`/scheduling/timetables/${timetableId}`);
        setGrid(r.data);
        const firstSection = r.data.entries[0]?.section_name;
        if (firstSection) setFilter(`S:${firstSection}`);
      } catch (err) {
        setError(apiErrorMessage(err));
      }
    })();
  }, [timetableId]);

  const sections = useMemo(
    () => Array.from(new Set(grid?.entries.map((e) => e.section_name) ?? [])).sort(),
    [grid]
  );
  const teachers = useMemo(
    () => Array.from(new Set(grid?.entries.map((e) => e.teacher_name) ?? [])).sort(),
    [grid]
  );

  const blocks = useMemo(
    () => (grid ? mergeBlocks(grid.entries, filter) : []),
    [grid, filter]
  );

  // Max slot number per day (assume 6)
  const maxSlot = 6;

  const cellAt = (day: string, slot: number) =>
    blocks.find((b) => b.day === day && b.slot_number === slot);

  const isCovered = (day: string, slot: number) =>
    blocks.some(
      (b) => b.day === day && slot > b.slot_number && slot < b.slot_number + b.rowSpan
    );

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <Link className="back-link" to="/schedules">
            <ArrowLeft size={16} /> All schedules
          </Link>
          <h1>{grid?.name ?? "Loading…"}</h1>
          {grid && (
            <p className="muted">
              <span className="pill good">0 violations</span>{" "}
              Soft penalty {Math.round(grid.soft_penalty)} ·{" "}
              Algorithm {grid.algorithm}
            </p>
          )}
        </div>
        <div className="filter-box">
          <Calendar size={16} />
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <optgroup label="Sections">
              {sections.map((s) => (
                <option key={`S:${s}`} value={`S:${s}`}>Section {s}</option>
              ))}
            </optgroup>
            <optgroup label="Teachers">
              {teachers.map((t) => (
                <option key={`T:${t}`} value={`T:${t}`}>{t}</option>
              ))}
            </optgroup>
          </select>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      {!grid ? (
        <div className="loading-block"><Loader2 className="spin" size={28} /> Loading timetable…</div>
      ) : (
        <section className="card">
          <table className="grid">
            <thead>
              <tr>
                <th></th>
                {DAYS.map((d) => (
                  <th key={d} className="day-header">
                    {d.charAt(0) + d.slice(1).toLowerCase()}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: maxSlot }, (_, i) => i + 1).map((slot) => (
                <tr key={slot}>
                  <th className="slot-header">Slot {slot}</th>
                  {DAYS.map((day) => {
                    if (isCovered(day, slot)) return null;
                    const block = cellAt(day, slot);
                    if (!block) {
                      return <td key={day} className="empty-cell">—</td>;
                    }
                    return (
                      <td
                        key={day}
                        rowSpan={block.rowSpan}
                        className={`class-cell ${block.session_type === "LAB" ? "lab" : ""}`}
                      >
                        <div className="cc-code">{block.course_code}</div>
                        <div className="cc-title">{block.course_title}</div>
                        <div className="cc-meta">
                          <span>{block.room_code}</span>
                          {filter.startsWith("S:") && (
                            <span><Users size={11} /> {block.teacher_name}</span>
                          )}
                          {filter.startsWith("T:") && (
                            <span>{block.section_name}</span>
                          )}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
