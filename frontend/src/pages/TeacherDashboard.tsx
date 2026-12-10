import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BookOpen, Calendar, Clock, Loader2, PlusCircle, XCircle,
} from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type {
  CancelResponse, CancellationRow, TimetableGrid,
} from "../types/api";

const DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"];
const MAX_SLOT = 6;

interface Block {
  entry_ids: number[];
  day: string;
  slot_number: number;
  rowSpan: number;
  course_code: string;
  course_title: string;
  section_name: string;
  room_code: string;
  session_type: string;
  cancelled: boolean;
}

export default function TeacherDashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [grid, setGrid] = useState<TimetableGrid | null>(null);
  const [cancellations, setCancellations] = useState<CancellationRow[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [cancelTarget, setCancelTarget] = useState<Block | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [cancelling, setCancelling] = useState(false);

  const reload = async () => {
    setLoading(true);
    try {
      const [g, c] = await Promise.all([
        api.get<TimetableGrid>("/me/timetable"),
        api.get<CancellationRow[]>("/cancellations/me"),
      ]);
      setGrid(g.data);
      setCancellations(c.data);
    } catch (err) {
      const e = err as { response?: { status?: number } };
      if (e?.response?.status === 404) {
        setError(
          "Your timetable has not been generated yet. Ask the administrator to run the scheduler.",
        );
        setGrid(null);
      } else if (e?.response?.status === 403) {
        setError("This view is for teachers only.");
      } else {
        setError(apiErrorMessage(err));
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); }, []);

  const cancelledIds = useMemo(
    () => new Set(cancellations.map((c) => c.timetable_entry_id)),
    [cancellations],
  );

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
      const ids = group.map((e) => e.entry_id);
      out.push({
        entry_ids: ids,
        day: group[0].day,
        slot_number: group[0].slot_number,
        rowSpan: group.length,
        course_code: group[0].course_code,
        course_title: group[0].course_title,
        section_name: group[0].section_name,
        room_code: group[0].room_code,
        session_type: group[0].session_type,
        cancelled: ids.some((id) => cancelledIds.has(id)),
      });
    }
    return out;
  }, [grid, cancelledIds]);

  const doCancel = async () => {
    if (!cancelTarget) return;
    setCancelling(true);
    try {
      for (const entryId of cancelTarget.entry_ids) {
        await api.post<CancelResponse>(`/cancellations/entry/${entryId}`, {
          reason: cancelReason || null,
          scope: "THIS_WEEK",
        });
      }
      setCancelTarget(null);
      setCancelReason("");
      await reload();
      window.dispatchEvent(new CustomEvent("iutsos:notifications-changed"));
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setCancelling(false);
    }
  };

  const cellAt = (day: string, slot: number) =>
    blocks.find((b) => b.day === day && b.slot_number === slot);
  const isCovered = (day: string, slot: number) =>
    blocks.some(
      (b) => b.day === day && slot > b.slot_number && slot < b.slot_number + b.rowSpan,
    );

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Welcome, {user?.full_name}</h1>
          <p className="muted">
            {grid
              ? `Your teaching schedule for ${grid.name}`
              : "Your teaching schedule"}
          </p>
        </div>
        <button className="btn-primary" onClick={() => navigate("/extra-classes")}>
          <PlusCircle size={16} /> Request Extra Class
        </button>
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
        <div className="stat-card tone-red">
          <div className="stat-icon"><XCircle size={22} /></div>
          <div>
            <div className="stat-value">{cancellations.length}</div>
            <div className="stat-label">Cancellations</div>
          </div>
        </div>
      </section>

      {loading ? (
        <div className="loading-block">
          <Loader2 className="spin" size={28} /> Loading…
        </div>
      ) : grid && grid.entries.length > 0 ? (
        <section className="card">
          <h2 style={{ marginBottom: 16 }}>
            Weekly schedule <span className="muted" style={{ fontWeight: 400, fontSize: 13 }}>
              — hover a class and click ✕ to cancel
            </span>
          </h2>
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
                    if (isCovered(day, slot)) return null;
                    const b = cellAt(day, slot);
                    if (!b) return <td key={day} className="empty-cell">—</td>;
                    return (
                      <td
                        key={day}
                        rowSpan={b.rowSpan}
                        className={`class-cell ${b.session_type === "LAB" ? "lab" : ""} ${
                          b.cancelled ? "cancelled" : ""
                        }`}
                      >
                        <div className="cc-header-row">
                          <div className="cc-code">{b.course_code}</div>
                          {!b.cancelled && (
                            <button
                              className="cc-cancel"
                              title="Cancel this class"
                              onClick={() => setCancelTarget(b)}
                            >
                              <XCircle size={14} />
                            </button>
                          )}
                          {b.cancelled && (
                            <span className="cc-cancelled-badge">CANCELLED</span>
                          )}
                        </div>
                        <div className="cc-title">{b.course_title}</div>
                        <div className="cc-meta">
                          <span>{b.room_code}</span>
                          <span>{b.section_name}</span>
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
        <div className="card">
          <p className="empty">You have no scheduled sessions.</p>
        </div>
      ) : null}

      {cancelTarget && (
        <div
          className="modal-backdrop"
          onClick={() => !cancelling && setCancelTarget(null)}
        >
          <div
            className="modal"
            style={{ maxWidth: 460 }}
            onClick={(e) => e.stopPropagation()}
          >
            <h2>
              <XCircle size={20} /> Cancel class
            </h2>
            <p className="muted">
              <strong>{cancelTarget.course_code}</strong> — {cancelTarget.course_title}
              <br />
              {cancelTarget.day.charAt(0) + cancelTarget.day.slice(1).toLowerCase()},
              slot {cancelTarget.slot_number} · section {cancelTarget.section_name}
            </p>
            <label>
              <span>Reason (optional)</span>
              <textarea
                value={cancelReason}
                onChange={(e) => setCancelReason(e.target.value)}
                placeholder="Medical leave, conference, official duty…"
                rows={3}
                style={{
                  font: "inherit",
                  padding: 9,
                  borderRadius: 8,
                  border: "1px solid var(--line)",
                  width: "100%",
                }}
              />
            </label>
            <p className="muted" style={{ fontSize: 13 }}>
              All enrolled students will be notified. You can request a
              replacement slot later from the{" "}
              <strong>Extra Classes</strong> page.
            </p>
            <div className="modal-actions">
              <button
                className="btn-ghost"
                onClick={() => setCancelTarget(null)}
                disabled={cancelling}
              >
                Keep class
              </button>
              <button
                className="btn-primary"
                onClick={doCancel}
                disabled={cancelling}
              >
                {cancelling ? (
                  <>
                    <Loader2 size={16} className="spin" /> Cancelling…
                  </>
                ) : (
                  "Cancel class"
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}