import { useEffect, useState } from "react";
import { Building2 } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Department } from "../types/api";

export default function DepartmentsPage() {
  const [rows, setRows] = useState<Department[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<Department[]>("/departments")
      .then((r) => setRows(r.data))
      .catch((err) => setError(apiErrorMessage(err)));
  }, []);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Departments</h1>
          <p className="muted">Academic departments at BULC</p>
        </div>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-blue">
          <div className="stat-icon"><Building2 size={22} /></div>
          <div>
            <div className="stat-value">{rows.length}</div>
            <div className="stat-label">Departments</div>
          </div>
        </div>
      </section>

      <section className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Description</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.id}>
                <td><strong>{d.code}</strong></td>
                <td>{d.name}</td>
                <td className="muted">{d.description ?? "—"}</td>
                <td>
                  <span className={d.is_active ? "pill good" : "pill"}>
                    {d.is_active ? "Active" : "Inactive"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}