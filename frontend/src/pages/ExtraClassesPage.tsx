import { useEffect, useState } from "react";
import {
  AlertCircle, Clock, Loader2, Plus, Sparkles,
} from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";

interface Offering {
  id: number;
  course_code: string;
  course_title: string;
  section_name: string;
  teacher_name: string;
}

interface Candidate {
  time_slot_id: number;
  room_id: number;
  day: string;
  slot_number: number;
  start_time: string;
  end_time: string;
  room_code: string;
  student_attendance: number;
  student_total: number;
  attendance_pct: number;
}

interface SuggestResponse {
  offering_id: number;
  course_code: string;
  course_title: string;
  section_name: string;
  teacher_name: string;
  student_total: number;
  candidates: Candidate[];
}

interface ExtraClassRow {
  id: number;
  offering_id: number;
  course_code: string;
  course_title: string;
  section_name: string;
  teacher_name: string;
  day: string;
  slot_number: number;
  start_time: string;
  end_time: string;
  room_code: string;
  notes: string | null;
  scheduled_at: string;
}

export default function ExtraClassesPage() {
  const [offerings, setOfferings] = useState<Offering[]>([]);
  const [existing, setExisting] = useState<ExtraClassRow[]>([]);
  const [offeringId, setOfferingId] = useState<number | null>(null);
  const [suggestion, setSuggestion] = useState<SuggestResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState("");

  const reload = async () => {
    try {
      const [o, e] = await Promise.all([
        api.get<Offering[]>("/extra-class/my-offerings"),
        api.get<ExtraClassRow[]>("/extra-class/me"),
      ]);
      setOfferings(o.data);
      setExisting(e.data);
      if (o.data.length > 0 && offeringId === null) {
        setOfferingId(o.data[0].id);
      }
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  useEffect(() => {
    reload();
  }, []);

  const suggest = async () => {
    if (offeringId === null) return;
    setBusy(true);
    setError("");
    setSuggestion(null);
    setReport("");
    try {
      const r = await api.post<SuggestResponse>("/extra-class/suggest", {
        offering_id: offeringId,
      });
      setSuggestion(r.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const schedule = async (c: Candidate) => {
    if (!suggestion) return;
    setScheduling(true);
    setError("");
    try {
      await api.post("/extra-class/schedule", {
        offering_id: suggestion.offering_id,
        time_slot_id: c.time_slot_id,
        room_id: c.room_id,
      });
      setReport(
        `Scheduled ${suggestion.course_code} on ${c.day} slot ${c.slot_number} in ${c.room_code}. All ${c.student_attendance} available students notified.`,
      );
      setSuggestion(null);
      await reload();
      window.dispatchEvent(new CustomEvent("iutsos:notifications-changed"));
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setScheduling(false);
    }
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Extra Class Scheduler</h1>
          <p className="muted">
            Schedule supplementary sessions. The system finds slots with maximum
            student attendance.
          </p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}
      {report && (
        <div
          className="alert error"
          style={{ background: "#e6f5ec", color: "#23854d" }}
        >
          {report}
        </div>
      )}

      <section className="card">
        {offerings.length === 0 ? (
          <div
            className="alert error"
            style={{ background: "#fff5e6", color: "#b57a3e", margin: 0 }}
          >
            <AlertCircle size={16} />
            No course offerings are assigned to you yet. Contact the administrator
            to assign you to one or more courses before requesting an extra class.
          </div>
        ) : (
          <div
            style={{
              display: "flex",
              gap: 12,
              flexWrap: "wrap",
              alignItems: "flex-end",
            }}
          >
            <label
              style={{ flex: 1, minWidth: 250, marginBottom: 0 }}
            >
              <span>Course offering</span>
              <select
                value={offeringId ?? ""}
                onChange={(e) => {
                  setOfferingId(Number(e.target.value));
                  setSuggestion(null);
                }}
              >
                {offerings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.course_code} — {o.course_title} ({o.section_name})
                  </option>
                ))}
              </select>
            </label>
            <button
              className="btn-primary"
              onClick={suggest}
              disabled={busy || offeringId === null}
            >
              {busy ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <Sparkles size={16} />
              )}{" "}
              Suggest slots
            </button>
          </div>
        )}
      </section>

      {suggestion && (
        <section className="card">
          <div className="card-header">
            <h2>Candidate slots — {suggestion.course_code}</h2>
            <span className="muted">
              {suggestion.student_total} enrolled students
            </span>
          </div>
          {suggestion.candidates.length === 0 ? (
            <p className="empty">
              No feasible slots — every candidate conflicts with the teacher's
              schedule, the enrolled students' existing classes, or room
              availability.
            </p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Day</th>
                  <th>Slot</th>
                  <th>Time</th>
                  <th>Room</th>
                  <th>Attendance</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {suggestion.candidates.map((c, i) => (
                  <tr key={`${c.time_slot_id}-${c.room_id}`}>
                    <td>
                      <strong>
                        {c.day.charAt(0) + c.day.slice(1).toLowerCase()}
                      </strong>
                    </td>
                    <td>{c.slot_number}</td>
                    <td className="muted">
                      {c.start_time} – {c.end_time}
                    </td>
                    <td>
                      <code>{c.room_code}</code>
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          c.attendance_pct >= 80
                            ? "good"
                            : c.attendance_pct >= 50
                            ? ""
                            : "bad"
                        }`}
                      >
                        {c.student_attendance}/{c.student_total} (
                        {c.attendance_pct}%)
                      </span>
                    </td>
                    <td>
                      <button
                        className={i === 0 ? "btn-primary" : "btn-ghost"}
                        disabled={scheduling}
                        onClick={() => schedule(c)}
                      >
                        <Plus size={14} /> Schedule
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      <section className="card">
        <h2 style={{ fontSize: 16, marginBottom: 12 }}>
          Scheduled extra classes
        </h2>
        {existing.length === 0 ? (
          <p className="empty">No extra classes scheduled yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Course</th>
                <th>Section</th>
                <th>Day</th>
                <th>Time</th>
                <th>Room</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {existing.map((e) => (
                <tr key={e.id}>
                  <td>
                    <strong>{e.course_code}</strong> — {e.course_title}
                  </td>
                  <td>{e.section_name}</td>
                  <td>
                    {e.day.charAt(0) + e.day.slice(1).toLowerCase()}
                  </td>
                  <td className="muted">
                    <Clock size={12} /> {e.start_time} – {e.end_time} (slot{" "}
                    {e.slot_number})
                  </td>
                  <td>
                    <code>{e.room_code}</code>
                  </td>
                  <td className="muted">{e.notes ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}