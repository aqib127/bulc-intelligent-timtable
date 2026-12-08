import { type FormEvent, useEffect, useState } from "react";
import { DoorOpen, Pencil, Plus, Trash2 } from "lucide-react";
import { api, apiErrorMessage } from "../lib/api";
import type { Room } from "../types/api";
import Modal from "../components/Modal";

interface RoomForm {
  room_code: string;
  building: string;
  floor: number | null;
  capacity: number;
  room_type: string;
}

const EMPTY: RoomForm = {
  room_code: "",
  building: "Main Block",
  floor: 1,
  capacity: 60,
  room_type: "LECTURE_HALL",
};

export default function RoomsPage() {
  const [rows, setRows] = useState<Room[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Room | null>(null);
  const [form, setForm] = useState<RoomForm>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  const reload = async () => {
    setLoading(true);
    try {
      const r = await api.get<Room[]>("/rooms");
      setRows(r.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); }, []);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY);
    setFormError("");
    setModalOpen(true);
  };

  const openEdit = (r: Room) => {
    setEditing(r);
    setForm({
      room_code: r.room_code,
      building: r.building,
      floor: r.floor,
      capacity: r.capacity,
      room_type: r.room_type,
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
        await api.patch(`/rooms/${editing.id}`, {
          building: form.building,
          floor: form.floor,
          capacity: form.capacity,
          room_type: form.room_type,
        });
      } else {
        await api.post("/rooms", form);
      }
      setModalOpen(false);
      reload();
    } catch (err) {
      setFormError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (r: Room) => {
    if (!confirm(`Deactivate room ${r.room_code}?`)) return;
    try {
      await api.patch(`/rooms/${r.id}`, { is_active: false });
      reload();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  const lectureCount = rows.filter((r) => r.room_type === "LECTURE_HALL").length;
  const labCount = rows.filter((r) => r.room_type === "LABORATORY").length;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Rooms & Laboratories</h1>
          <p className="muted">Physical spaces available for scheduling</p>
        </div>
        <button className="btn-primary" onClick={openCreate}>
          <Plus size={16} /> Add room
        </button>
      </header>

      {error && <div className="alert error">{error}</div>}

      <section className="stat-grid">
        <div className="stat-card tone-orange">
          <div className="stat-icon"><DoorOpen size={22} /></div>
          <div>
            <div className="stat-value">{rows.length}</div>
            <div className="stat-label">Total rooms</div>
          </div>
        </div>
        <div className="stat-card tone-blue">
          <div className="stat-icon"><DoorOpen size={22} /></div>
          <div>
            <div className="stat-value">{lectureCount}</div>
            <div className="stat-label">Lecture halls</div>
          </div>
        </div>
        <div className="stat-card tone-green">
          <div className="stat-icon"><DoorOpen size={22} /></div>
          <div>
            <div className="stat-value">{labCount}</div>
            <div className="stat-label">Labs</div>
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
                <th>Building</th>
                <th>Floor</th>
                <th>Capacity</th>
                <th>Type</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td><strong>{r.room_code}</strong></td>
                  <td>{r.building}</td>
                  <td>{r.floor ?? "—"}</td>
                  <td>{r.capacity}</td>
                  <td><span className="pill">{r.room_type}</span></td>
                  <td>
                    <span className={r.is_active ? "pill good" : "pill"}>
                      {r.is_active ? "Active" : "Inactive"}
                    </span>
                  </td>
                  <td>
                    <button className="btn-icon" onClick={() => openEdit(r)} title="Edit">
                      <Pencil size={16} />
                    </button>
                    {r.is_active && (
                      <button className="btn-icon danger" onClick={() => remove(r)} title="Deactivate">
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
        title={editing ? `Edit room ${editing.room_code}` : "Add room"}
        onClose={() => !busy && setModalOpen(false)}
      >
        <form onSubmit={submit}>
          {!editing && (
            <label>
              <span>Room code</span>
              <input
                value={form.room_code}
                onChange={(e) => setForm({ ...form, room_code: e.target.value })}
                required
                placeholder="LH-15"
              />
            </label>
          )}
          <label>
            <span>Building</span>
            <input
              value={form.building}
              onChange={(e) => setForm({ ...form, building: e.target.value })}
              required
            />
          </label>
          <label>
            <span>Floor</span>
            <input
              type="number"
              value={form.floor ?? ""}
              onChange={(e) => setForm({ ...form, floor: e.target.value ? Number(e.target.value) : null })}
            />
          </label>
          <label>
            <span>Capacity</span>
            <input
              type="number"
              min={1}
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })}
              required
            />
          </label>
          <label>
            <span>Room type</span>
            <select
              value={form.room_type}
              onChange={(e) => setForm({ ...form, room_type: e.target.value })}
            >
              <option value="LECTURE_HALL">Lecture hall</option>
              <option value="LABORATORY">Laboratory</option>
              <option value="MULTIPURPOSE">Multipurpose</option>
            </select>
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
