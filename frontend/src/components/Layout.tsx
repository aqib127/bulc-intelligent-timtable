import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, Calendar, LogOut, Building2, GraduationCap,
  Users, DoorOpen, Layers, Upload, Moon, Sun,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "../lib/auth";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("iutsos.theme") === "dark";
    setDark(saved);
    document.documentElement.classList.toggle("dark", saved);
  }, []);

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
          <button className="btn-icon theme-toggle" onClick={toggleTheme} title={dark ? "Light mode" : "Dark mode"}>
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </div>

        <nav className="sidebar-nav">
          <NavLink to="/" end className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <LayoutDashboard size={18} />
            <span>{homeLabel}</span>
          </NavLink>

          {role === "ADMIN" && (
            <NavLink to="/schedules" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
              <Calendar size={18} />
              <span>Schedules</span>
            </NavLink>
          )}

          {role === "ADMIN" && (
            <>
              <div className="nav-section">Data</div>
              <NavLink to="/departments" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                <Building2 size={18} />
                <span>Departments</span>
              </NavLink>
              <NavLink to="/courses" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                <GraduationCap size={18} />
                <span>Courses</span>
              </NavLink>
              <NavLink to="/teachers" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                <Users size={18} />
                <span>Faculty</span>
              </NavLink>
              <NavLink to="/rooms" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                <DoorOpen size={18} />
                <span>Rooms</span>
              </NavLink>
              <NavLink to="/sections" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                <Layers size={18} />
                <span>Sections</span>
              </NavLink>
              <div className="nav-section">Import</div>
              <NavLink to="/data-import" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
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
