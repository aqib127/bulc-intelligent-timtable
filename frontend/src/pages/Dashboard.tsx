import { type ReactNode, useEffect, useState } from "react";
import {
  Building2, BookOpen, Users, DoorOpen, CalendarClock, AlertTriangle,
} from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type {
  Department, Course, Teacher, Room, TimetableSummary,
} from "../types/api";

interface Stat {
  label: string;
  value: number | string;
  icon: ReactNode;
  tone: string;
}

export default function Dashboard() {
  const [stats, setStats] = useState<Stat[]>([]);
  const [timetables, setTimetables] = useState<TimetableSummary[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const [d, c, t, r, tt] = await Promise.all([
          api.get<Department[]>("/departments"),
          api.get<Course[]>("/courses"),
          api.get<Teacher[]>("/teachers"),
          api.get<Room[]>("/rooms"),
          api.get<TimetableSummary[]>("/scheduling/timetables"),
        ]);
        setTimetables(tt.data);
        const latest = tt.data[0];
        setStats([
          { label: "Departments", value: d.data.length, icon: <Building2 size={22} />, tone: "blue" },
          { label: "Courses", value: c.data.length, icon: <BookOpen size={22} />, tone: "green" },
          { label: "Teachers", value: t.data.length, icon: <Users size={22} />, tone: "purple" },
          { label: "Rooms", value: r.data.length, icon: <DoorOpen size={22} />, tone: "orange" },
          {
            label: "Schedules generated",
            value: tt.data.length,
            icon: <CalendarClock size={22} />,
            tone: "teal",
          },
          {
            label: "Latest soft penalty",
            value: latest ? Math.round(latest.soft_penalty) : "—",
            icon: <AlertTriangle size={22} />,
            tone: "red",
          },
        ]);
      } catch (err) {
        setError(apiErrorMessage(err));
      }
    })();
  }, []);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">
            System-wide overview of the current academic term.
          </p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        {stats.map((s) => (
          <div key={s.label} className={`stat-card tone-${s.tone}`}>
            <div className="stat-icon">{s.icon}</div>
            <div>
              <div className="stat-value">{s.value}</div>
              <div className="stat-label">{s.label}</div>
            </div>
          </div>
        ))}
      </section>

      <section className="card">
        <div className="card-header">
          <h2>Recent schedules</h2>
          <a className="link" href="/schedules">View all →</a>
        </div>
        {timetables.length === 0 ? (
          <p className="empty">
            No timetables generated yet. Go to <strong>Schedules</strong> to
            generate one.
          </p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Algorithm</th>
                <th>Violations</th>
                <th>Soft penalty</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {timetables.slice(0, 5).map((t) => (
                <tr key={t.id}>
                  <td><a href={`/schedules/${t.id}`} className="link">{t.name}</a></td>
                  <td>{t.algorithm_name ?? "—"}</td>
                  <td>
                    <span className={t.hard_violations === 0 ? "pill good" : "pill bad"}>
                      {t.hard_violations}
                    </span>
                  </td>
                  <td>{Math.round(t.soft_penalty)}</td>
                  <td><span className="pill">{t.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
