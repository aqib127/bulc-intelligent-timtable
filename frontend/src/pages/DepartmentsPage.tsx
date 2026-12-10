import { type FormEvent, useEffect, useState } from "react";
import { Building2, Pencil, Plus, Trash2 } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Department } from "../types/api";
import Modal from "../components/Modal";

interface DepartmentForm {
  name: string;
  code: string;
  description: string;
}

const EMPTY: DepartmentForm = { name: "", code: "", description: "" };

export default function DepartmentsPage() {
  const [rows, setRows] = useState<Department[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Department | null>(null);
  const [form, setForm] = useState<DepartmentForm>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  const reload = async () => {
    setLoading(true);
    try {
      const r = await api.get<Department[]>("/departments");
      setRows(r.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    reload();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    setFormError("");
    setModalOpen(true);
  };

  const openEdit = (d: Department) => {
    setEditing(d);
    setForm({
      name: d.name,
      code: d.code,
      description: d.description ?? "",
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
        await api.patch(`/departments/${editing.id}`, {
          name: form.name,
          description: form.description || null,
        });
      } else {
        await api.post("/departments", {
          name: form.name,
          code: form.code,
          description: form.description || null,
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

  const deactivate = async (d: Department) => {
    if (!confirm(`Deactivate department "${d.name}"? Existing data is preserved.`))
      return;
    try {
      await api.delete(`/departments/${d.id}`);
      reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  const activeCount = rows.filter((d) => d.is_active).length;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Departments</h1>
          <p className="muted">Academic departments at BULC</p>
        </div>
        <button className="btn-primary" onClick={openCreate}>
          <Plus size={16} /> Add department
        </button>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-blue">
          <div className="stat-icon">
            <Building2 size={22} />
          </div>
          <div>
            <div className="stat-value">{activeCount}</div>
            <div className="stat-label">Active departments</div>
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
                <th>Name</th>
                <th>Description</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.id}>
                  <td>
                    <strong>{d.code}</strong>
                  </td>
                  <td>{d.name}</td>
                  <td className="muted">{d.description ?? "—"}</td>
                  <td>
                    <span className={d.is_active ? "pill good" : "pill"}>
                      {d.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td>
                    <button
                      className="btn-icon"
                      onClick={() => openEdit(d)}
                      title="Edit"
                    >
                      <Pencil size={16} />
                    </button>
                    {d.is_active && (
                      <button
                        className="btn-icon danger"
                        onClick={() => deactivate(d)}
                        title="Deactivate"
                      >
                        <Trash2 size={16} />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <Modal
        open={modalOpen}
        title={editing ? `Edit department ${editing.code}` : "Add department"}
        onClose={() => !busy && setModalOpen(false)}
      >
        <form onSubmit={submit}>
          <label>
            <span>Name</span>
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
              placeholder="Computer Science"
            />
          </label>
          {!editing && (
            <label>
              <span>Code</span>
              <input
                value={form.code}
                onChange={(e) =>
                  setForm({ ...form, code: e.target.value.toUpperCase() })
                }
                required
                placeholder="CS"
                maxLength={20}
              />
            </label>
          )}
          <label>
            <span>Description (optional)</span>
            <input
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="BULC Computer Science Department"
            />
          </label>

          {formError && <div className="alert error">{formError}</div>}

          <div className="modal-actions">
            <button
              type="button"
              className="btn-ghost"
              onClick={() => setModalOpen(false)}
            >
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Saving…" : editing ? "Save changes" : "Create"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}