import { useEffect, useMemo, useState } from "react";
import { BookOpen, Calendar, Clock } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { TimetableGrid } from "../types/api";

const DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"];
const MAX_SLOT = 6;

interface Block {
  day: string;
  start: number;
  span: number;
  entry: TimetableGrid["entries"][number];
}

export default function TeacherDashboard() {
  const { user } = useAuth();
  const [grid, setGrid] = useState<TimetableGrid | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const r = await api.get<TimetableGrid>("/me/timetable");
        setGrid(r.data);
      } catch (err: unknown) {
        const e = err as { response?: { status?: number } };
        if (e?.response?.status === 404) {
          setError("Your timetable has not been generated yet. Ask the administrator to run the scheduler.");
        } else if (e?.response?.status === 403) {
          setError("This view is for teachers only.");
        } else {
          setError(apiErrorMessage(err));
        }
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const courses = useMemo(
    () => (grid ? Array.from(new Set(grid.entries.map((e) => e.course_code))) : []),
    [grid],
  );
  const sections = useMemo(
    () => (grid ? Array.from(new Set(grid.entries.map((e) => e.section_name))) : []),
    [grid],
  );

  const blocks: Block[] = useMemo(() => {
    if (!grid) return [];
    const byKey = new Map<string, TimetableGrid["entries"]>();
    for (const e of grid.entries) {
      const k = `${e.offering_id}-${e.day}`;
      if (!byKey.has(k)) byKey.set(k, []);
      byKey.get(k)!.push(e);
    }
    const out: Block[] = [];
    for (const group of byKey.values()) {
      group.sort((a, b) => a.slot_number - b.slot_number);
      out.push({
        day: group[0].day,
        start: group[0].slot_number,
        span: group.length,
        entry: group[0],
      });
    }
    return out;
  }, [grid]);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Welcome, {user?.full_name}</h1>
          <p className="muted">
            {grid ? `Your teaching schedule for ${grid.name}` : "Your teaching schedule"}
          </p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-blue">
          <div className="stat-icon"><BookOpen size={22} /></div>
          <div>
            <div className="stat-value">{courses.length}</div>
            <div className="stat-label">Courses</div>
          </div>
        </div>
        <div className="stat-card tone-green">
          <div className="stat-icon"><Clock size={22} /></div>
          <div>
            <div className="stat-value">{grid?.entries.length ?? 0}h</div>
            <div className="stat-label">Weekly hours</div>
          </div>
        </div>
        <div className="stat-card tone-purple">
          <div className="stat-icon"><Calendar size={22} /></div>
          <div>
            <div className="stat-value">{sections.length}</div>
            <div className="stat-label">Sections taught</div>
          </div>
        </div>
      </section>

      {loading ? (
        <div className="loading-block">Loading…</div>
      ) : grid && grid.entries.length > 0 ? (
        <section className="card">
          <h2 style={{ marginBottom: 16 }}>Weekly schedule</h2>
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
              {Array.from({ length: MAX_SLOT }, (_, i) => i + 1).map((slot) => (
                <tr key={slot}>
                  <th className="slot-header">Slot {slot}</th>
                  {DAYS.map((day) => {
                    if (blocks.some((b) => b.day === day && slot > b.start && slot < b.start + b.span)) {
                      return null;
                    }
                    const b = blocks.find((x) => x.day === day && x.start === slot);
                    if (!b) return <td key={day} className="empty-cell">—</td>;
                    return (
                      <td
                        key={day}
                        rowSpan={b.span}
                        className={`class-cell ${b.entry.session_type === "LAB" ? "lab" : ""}`}
                      >
                        <div className="cc-code">{b.entry.course_code}</div>
                        <div className="cc-title">{b.entry.course_title}</div>
                        <div className="cc-meta">
                          <span>{b.entry.room_code}</span>
                          <span>{b.entry.section_name}</span>
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : grid ? (
        <div className="card"><p className="empty">You have no scheduled sessions.</p></div>
      ) : null}
    </div>
  );
}