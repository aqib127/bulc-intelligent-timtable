import { useEffect, useState } from "react";
import { Layers } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Section } from "../types/api";

export default function SectionsPage() {
  const [rows, setRows] = useState<Section[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<Section[]>("/sections")
      .then((r) => setRows(r.data))
      .catch((err) => setError(apiErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  const semesterGroups: Record<number, Section[]> = {};
  for (const s of rows) {
    (semesterGroups[s.semester_number] ??= []).push(s);
  }

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Sections & Batches</h1>
          <p className="muted">Student cohorts across all programs and semesters</p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-purple">
          <div className="stat-icon"><Layers size={22} /></div>
          <div>
            <div className="stat-value">{rows.length}</div>
            <div className="stat-label">Total sections</div>
          </div>
        </div>
        <div className="stat-card tone-teal">
          <div className="stat-icon"><Layers size={22} /></div>
          <div>
            <div className="stat-value">{Object.keys(semesterGroups).length}</div>
            <div className="stat-label">Semesters active</div>
          </div>
        </div>
      </section>

      {loading ? (
        <p className="empty">Loading…</p>
      ) : (
        Object.keys(semesterGroups)
          .sort((a, b) => Number(a) - Number(b))
          .map((sem) => (
            <section key={sem} className="card">
              <h2 style={{ fontSize: 16, marginBottom: 12 }}>
                Semester {sem} — {semesterGroups[Number(sem)].length} section(s)
              </h2>
              <table className="table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Batch year</th>
                    <th>Student strength</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {semesterGroups[Number(sem)].map((s) => (
                    <tr key={s.id}>
                      <td><strong>{s.name}</strong></td>
                      <td>{s.batch_year}</td>
                      <td>{s.student_strength}</td>
                      <td>
                        <span className={s.is_active ? "pill good" : "pill"}>
                          {s.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ))
      )}
    </div>
  );
}
