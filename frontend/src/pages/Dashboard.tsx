import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle, BookOpen, Building2, CalendarClock, DoorOpen, Users,
} from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type {
  Course, Department, Room, Teacher, TimetableSummary,
} from "../types/api";

interface Stat { label: string; value: number | string; icon: React.ReactNode; tone: string; }

export default function Dashboard() {
  const [stats, setStats] = useState<Stat[]>([]);
  const [timetables, setTimetables] = useState<TimetableSummary[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [depts, setDepts] = useState<Department[]>([]);
  const [teachers, setTeachers] = useState<Teacher[]>([]);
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
        setDepts(d.data);
        setCourses(c.data);
        setTeachers(t.data);
        setTimetables(tt.data);
        const latest = tt.data[0];
        setStats([
          { label: "Departments", value: d.data.length, icon: <Building2 size={22} />, tone: "blue" },
          { label: "Courses", value: c.data.length, icon: <BookOpen size={22} />, tone: "green" },
          { label: "Teachers", value: t.data.length, icon: <Users size={22} />, tone: "purple" },
          { label: "Rooms", value: r.data.length, icon: <DoorOpen size={22} />, tone: "orange" },
          { label: "Schedules", value: tt.data.length, icon: <CalendarClock size={22} />, tone: "teal" },
          {
            label: "Latest penalty",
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

  const coursesByDept = useMemo(() => {
    const m: Record<string, number> = {};
    for (const c of courses) {
      const d = depts.find((x) => x.id === c.department_id);
      const key = d?.code ?? "UNK";
      m[key] = (m[key] ?? 0) + 1;
    }
    return Object.entries(m).sort((a, b) => b[1] - a[1]);
  }, [courses, depts]);

  const teachersByType = useMemo(() => {
    const m: Record<string, number> = {};
    for (const t of teachers) {
      const k = t.employment_type ?? "UNKNOWN";
      m[k] = (m[k] ?? 0) + 1;
    }
    return Object.entries(m);
  }, [teachers]);

  const maxCourseCount = Math.max(1, ...coursesByDept.map(([, n]) => n));
  const maxTeacherCount = Math.max(1, ...teachersByType.map(([, n]) => n));

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p className="muted">System-wide overview of the current academic term.</p>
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

      <div className="chart-grid">
        <section className="card">
          <h2 className="chart-title">Courses per department</h2>
          <div className="bar-chart">
            {coursesByDept.length === 0 ? (
              <p className="empty">No data</p>
            ) : (
              coursesByDept.map(([code, n]) => (
                <div key={code} className="bar-row">
                  <span className="bar-label">{code}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${(n / maxCourseCount) * 100}%` }}
                    />
                  </div>
                  <span className="bar-value">{n}</span>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="card">
          <h2 className="chart-title">Faculty by employment type</h2>
          <div className="bar-chart">
            {teachersByType.length === 0 ? (
              <p className="empty">No data</p>
            ) : (
              teachersByType.map(([type, n]) => (
                <div key={type} className="bar-row">
                  <span className="bar-label">{type}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill alt"
                      style={{ width: `${(n / maxTeacherCount) * 100}%` }}
                    />
                  </div>
                  <span className="bar-value">{n}</span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <h2>Recent schedules</h2>
          <a className="link" href="/schedules">View all →</a>
        </div>
        {timetables.length === 0 ? (
          <p className="empty">
            No timetables yet. Go to <strong>Schedules</strong> to generate one.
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
