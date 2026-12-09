import { type FormEvent, useEffect, useState } from "react";
import { Pencil, Plus, Trash2, Users } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Department, Teacher } from "../types/api";
import Modal from "../components/Modal";

interface TeacherForm {
  department_id: number;
  employee_code: string;
  designation: string;
  employment_type: string;
  max_weekly_hours: number;
}

const EMPTY: TeacherForm = {
  department_id: 1,
  employee_code: "",
  designation: "Lecturer",
  employment_type: "FULL_TIME",
  max_weekly_hours: 18,
};

export default function TeachersPage() {
  const [rows, setRows] = useState<Teacher[]>([]);
  const [depts, setDepts] = useState<Department[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Teacher | null>(null);
  const [form, setForm] = useState<TeacherForm>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  const reload = async () => {
    setLoading(true);
    try {
      const [t, d] = await Promise.all([
        api.get<Teacher[]>("/teachers"),
        api.get<Department[]>("/departments"),
      ]);
      setRows(t.data);
      setDepts(d.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); }, []);

  const openCreate = () => {
    setEditing(null);
    setForm({ ...EMPTY, department_id: depts[0]?.id ?? 1 });
    setFormError("");
    setModalOpen(true);
  };

  const openEdit = (t: Teacher) => {
    setEditing(t);
    setForm({
      department_id: t.department_id,
      employee_code: t.employee_code,
      designation: t.designation ?? "",
      employment_type: t.employment_type ?? "FULL_TIME",
      max_weekly_hours: t.max_weekly_hours,
    });
    setFormError("");
    setModalOpen(true);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError("");
    setBusy(true);
    try {
      if (editing) {
        await api.patch(`/teachers/${editing.id}`, {
          designation: form.designation || null,
          employment_type: form.employment_type,
          max_weekly_hours: form.max_weekly_hours,
        });
      } else {
        const u = await api.post<{ id: number }>("/auth/register", {
          email: `t-${form.employee_code.replace(/^[Tt]-/, "").toLowerCase()}@bulc.edu.pk`,
          full_name: `Teacher ${form.employee_code}`,
          password: "Teacher@123456",
          role: "TEACHER",
        });
        await api.post("/teachers", {
          user_id: u.data.id,
          department_id: form.department_id,
          employee_code: form.employee_code,
          designation: form.designation || null,
          employment_type: form.employment_type,
          max_weekly_hours: form.max_weekly_hours,
        });
      }
      setModalOpen(false);
      reload();
    } catch (err) {
      setFormError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (t: Teacher) => {
    if (!confirm(`Deactivate teacher ${t.employee_code}?`)) return;
    try {
      await api.patch(`/teachers/${t.id}`, { is_active: false });
      reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Faculty</h1>
          <p className="muted">Teachers and instructors at BULC</p>
        </div>
        <button className="btn-primary" onClick={openCreate}>
          <Plus size={16} /> Add teacher
        </button>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-blue">
          <div className="stat-icon"><Users size={22} /></div>
          <div>
            <div className="stat-value">{rows.length}</div>
            <div className="stat-label">Total faculty</div>
          </div>
        </div>
      </section>

      <section className="card">
        {loading ? (
          <p className="empty">Loading…</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Designation</th>
                <th>Type</th>
                <th>Max hrs</th>
                <th>Department</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((t) => {
                const dept = depts.find((d) => d.id === t.department_id);
                return (
                  <tr key={t.id}>
                    <td><strong>{t.employee_code}</strong></td>
                    <td>{t.designation ?? "—"}</td>
                    <td><span className="pill">{t.employment_type}</span></td>
                    <td>{t.max_weekly_hours}</td>
                    <td>{dept?.code ?? "—"}</td>
                    <td>
                      <span className={t.is_active ? "pill good" : "pill"}>
                        {t.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td>
                      <button className="btn-icon" onClick={() => openEdit(t)} title="Edit">
                        <Pencil size={16} />
                      </button>
                      {t.is_active && (
                        <button className="btn-icon danger" onClick={() => remove(t)} title="Deactivate">
                          <Trash2 size={16} />
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      <Modal
        open={modalOpen}
        title={editing ? `Edit teacher ${editing.employee_code}` : "Add teacher"}
        onClose={() => !busy && setModalOpen(false)}
      >
        <form onSubmit={submit}>
          {!editing && (
            <>
              <label>
                <span>Employee code</span>
                <input
                  value={form.employee_code}
                  onChange={(e) => setForm({ ...form, employee_code: e.target.value })}
                  required
                  placeholder="T-101"
                />
              </label>
              <label>
                <span>Department</span>
                <select
                  value={form.department_id}
                  onChange={(e) => setForm({ ...form, department_id: Number(e.target.value) })}
                >
                  {depts.map((d) => (
                    <option key={d.id} value={d.id}>{d.code} — {d.name}</option>
                  ))}
                </select>
              </label>
            </>
          )}
          <label>
            <span>Designation</span>
            <select
              value={form.designation}
              onChange={(e) => setForm({ ...form, designation: e.target.value })}
            >
              <option>Lecturer</option>
              <option>Assistant Professor</option>
              <option>Associate Professor</option>
              <option>Professor</option>
              <option>Lab Instructor</option>
            </select>
          </label>
          <label>
            <span>Employment type</span>
            <select
              value={form.employment_type}
              onChange={(e) => setForm({ ...form, employment_type: e.target.value })}
            >
              <option value="FULL_TIME">Full-time</option>
              <option value="PART_TIME">Part-time</option>
              <option value="VISITING">Visiting</option>
            </select>
          </label>
          <label>
            <span>Max weekly hours</span>
            <input
              type="number"
              min={1}
              max={40}
              value={form.max_weekly_hours}
              onChange={(e) => setForm({ ...form, max_weekly_hours: Number(e.target.value) })}
            />
          </label>

          {formError && <div className="alert error">{formError}</div>}

          <div className="modal-actions">
            <button type="button" className="btn-ghost" onClick={() => setModalOpen(false)}>Cancel</button>
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Saving…" : editing ? "Save changes" : "Create"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
