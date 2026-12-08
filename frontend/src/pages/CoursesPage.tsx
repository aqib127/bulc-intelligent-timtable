import { useEffect, useState } from "react";
import { GraduationCap } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Course } from "../types/api";

export default function CoursesPage() {
  const [rows, setRows] = useState<Course[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Course[]>("/courses")
      .then((r) => setRows(r.data))
      .catch((err) => setError(apiErrorMessage(err)));
  }, []);

  const labCount = rows.filter((r) => r.course_type === "LAB").length;
  const lectureCount = rows.filter((r) => r.course_type === "LECTURE").length;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Courses</h1>
          <p className="muted">Course catalog across all departments</p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-blue">
          <div className="stat-icon"><GraduationCap size={22} /></div>
          <div>
            <div className="stat-value">{rows.length}</div>
            <div className="stat-label">Total courses</div>
          </div>
        </div>
        <div className="stat-card tone-green">
          <div className="stat-icon"><GraduationCap size={22} /></div>
          <div>
            <div className="stat-value">{lectureCount}</div>
            <div className="stat-label">Lecture courses</div>
          </div>
        </div>
        <div className="stat-card tone-orange">
          <div className="stat-icon"><GraduationCap size={22} /></div>
          <div>
            <div className="stat-value">{labCount}</div>
            <div className="stat-label">Lab courses</div>
          </div>
        </div>
      </section>

      <section className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Title</th>
              <th>Type</th>
              <th>Credit hours</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 100).map((c) => (
              <tr key={c.id}>
                <td><strong>{c.code}</strong></td>
                <td>{c.title}</td>
                <td><span className="pill">{c.course_type}</span></td>
                <td>{c.credit_hours}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}