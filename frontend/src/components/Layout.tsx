import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Bell, Calendar, Check, Clock, DoorOpen, GraduationCap, Layers,
  LayoutDashboard, LogOut, Moon, Sun, Upload, Users, Building2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";
import type { NotificationRow } from "../types/api";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [dark, setDark] = useState(false);
  const [notifications, setNotifications] = useState<NotificationRow[]>([]);
  const [bellOpen, setBellOpen] = useState(false);
  const bellRef = useRef<HTMLDivElement>(null);

  // Theme
  useEffect(() => {
    const saved = localStorage.getItem("iutsos.theme") === "dark";
    setDark(saved);
    document.documentElement.classList.toggle("dark", saved);
  }, []);

  // Notifications polling + event-based refresh
  useEffect(() => {
    let cancelled = false;
    const fetchNotifications = async () => {
      try {
        const r = await api.get<NotificationRow[]>("/cancellations/notifications/me");
        if (!cancelled) setNotifications(r.data);
      } catch {
        /* ignore — network or auth issues handled elsewhere */
      }
    };
    fetchNotifications();
    const intervalId = setInterval(fetchNotifications, 10_000);
    const onChanged = () => fetchNotifications();
    window.addEventListener("iutsos:notifications-changed", onChanged);
    return () => {
      cancelled = true;
      clearInterval(intervalId);
      window.removeEventListener("iutsos:notifications-changed", onChanged);
    };
  }, []);

  // Close bell on route change
  useEffect(() => {
    setBellOpen(false);
  }, [location.pathname]);

  // Close on outside click
  useEffect(() => {
    if (!bellOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) {
        setBellOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [bellOpen]);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    localStorage.setItem("iutsos.theme", next ? "dark" : "light");
    document.documentElement.classList.toggle("dark", next);
  };

  const onLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  const unread = notifications.filter((n) => !n.is_read).length;

  const markRead = async (id: number) => {
    try {
      await api.post(`/cancellations/notifications/${id}/read`);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)),
      );
    } catch {
      /* ignore */
    }
  };

  const role = user?.role ?? "";
  const homeLabel =
    role === "TEACHER" ? "My Schedule" :
    role === "STUDENT" ? "My Timetable" :
    "Dashboard";

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="brand-icon">B</span>
          <div>
            <div className="sidebar-title">IUTSOS</div>
            <div className="sidebar-sub">BULC</div>
          </div>
          <div style={{ marginLeft: "auto", display: "flex", gap: 4 }}>
            <div className="bell-wrapper" ref={bellRef}>
              <button
                className="btn-icon"
                onClick={() => setBellOpen((v) => !v)}
                title="Notifications"
              >
                <Bell size={18} />
                {unread > 0 && (
                  <span className="bell-badge">{unread > 9 ? "9+" : unread}</span>
                )}
              </button>
              {bellOpen && (
                <div className="bell-dropdown">
                  <div className="bell-header">
                    <strong>Notifications</strong>
                    <span className="muted" style={{ fontSize: 11 }}>
                      {notifications.length} total{unread > 0 ? ` · ${unread} unread` : ""}
                    </span>
                  </div>
                  {notifications.length === 0 ? (
                    <div className="bell-empty">No notifications yet</div>
                  ) : (
                    <div className="bell-list">
                      {notifications.map((n) => (
                        <div
                          key={n.id}
                          className={`bell-item ${n.is_read ? "read" : "unread"}`}
                          onClick={() => !n.is_read && markRead(n.id)}
                        >
                          <div className="bell-item-title">
                            {!n.is_read && <span className="bell-dot" />}
                            {n.title}
                          </div>
                          {n.body && <div className="bell-item-body">{n.body}</div>}
                          <div className="bell-item-time">
                            {new Date(n.created_at).toLocaleString()}
                          </div>
                          {!n.is_read && (
                            <Check
                              size={12}
                              style={{ float: "right", color: "var(--good)" }}
                            />
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
            <button
              className="btn-icon"
              onClick={toggleTheme}
              title={dark ? "Light mode" : "Dark mode"}
            >
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          </div>
        </div>

        <nav className="sidebar-nav">
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
          >
            <LayoutDashboard size={18} />
            <span>{homeLabel}</span>
          </NavLink>

          {role === "ADMIN" && (
            <NavLink
              to="/schedules"
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            >
              <Calendar size={18} />
              <span>Schedules</span>
            </NavLink>
          )}

          {(role === "ADMIN" || role === "TEACHER") && (
            <NavLink
              to="/extra-classes"
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            >
              <Clock size={18} />
              <span>Extra Classes</span>
            </NavLink>
          )}

          {role === "ADMIN" && (
            <>
              <div className="nav-section">Data</div>
              <NavLink
                to="/departments"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Building2 size={18} />
                <span>Departments</span>
              </NavLink>
              <NavLink
                to="/courses"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <GraduationCap size={18} />
                <span>Courses</span>
              </NavLink>
              <NavLink
                to="/teachers"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Users size={18} />
                <span>Faculty</span>
              </NavLink>
              <NavLink
                to="/rooms"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <DoorOpen size={18} />
                <span>Rooms</span>
              </NavLink>
              <NavLink
                to="/sections"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Layers size={18} />
                <span>Sections</span>
              </NavLink>
              <div className="nav-section">Import</div>
              <NavLink
                to="/data-import"
                className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
              >
                <Upload size={18} />
                <span>Data Import</span>
              </NavLink>
            </>
          )}
        </nav>

        <div className="sidebar-footer">
          <div className="user-chip">
            <div className="avatar">{user?.full_name.charAt(0) ?? "?"}</div>
            <div className="user-meta">
              <div className="user-name">{user?.full_name}</div>
              <div className="user-role">{user?.role}</div>
            </div>
          </div>
          <button className="btn-ghost" onClick={onLogout}>
            <LogOut size={16} /> Sign out
          </button>
        </div>
      </aside>

      <main className="main-area">
        <Outlet />
      </main>
    </div>
  );
}