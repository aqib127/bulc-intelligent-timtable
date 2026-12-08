import { FormEvent, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import { useAuth } from "../lib/auth";
import { apiErrorMessage } from "../lib/api";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [role, setRole] = useState("ADMIN");
  const [identifier, setIdentifier] = useState("admin@bulc.edu.pk");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const cleanIdentifier = identifier.trim();
    const cleanPassword = password.trim();
    console.log("[login] identifier:", JSON.stringify(cleanIdentifier),
                "password length:", cleanPassword.length,
                "has leading/trailing space:", password !== cleanPassword);
    try {
      await login(role, cleanIdentifier, cleanPassword);
      navigate("/", { replace: true });
    } catch (err) {
      const anyErr = err as { response?: { status?: number; data?: { detail?: string } } };
      if (anyErr?.response?.status === 401) {
        const detail = anyErr?.response?.data?.detail ?? "";
        setError(detail || `Incorrect ${role === "STUDENT" ? "enrollment number" : "email"} or password.`);
      } else {
        setError(apiErrorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  };

  const onRoleChange = (r: string) => {
    setRole(r);
    setError("");
    setPassword("");
    if (r === "STUDENT") setIdentifier("BULC-1001");
    else if (r === "TEACHER") setIdentifier("teacher001@bulc.edu.pk");
    else setIdentifier("admin@bulc.edu.pk");
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-hero">
          <span className="brand-icon large">B</span>
          <h1>IUTSOS</h1>
          <p>
            Intelligent University Timetable Scheduling<br />
            & Optimization System
          </p>
          <div className="campus-tag">Bahria University Lahore Campus</div>
        </div>

        <form className="login-form" onSubmit={submit} autoComplete="off">
          <h2>Sign in</h2>
          <p className="muted">Access your scheduling portal</p>

          <label>
            <span>Role</span>
            <select value={role} onChange={(e) => onRoleChange(e.target.value)}>
              <option value="ADMIN">Administrator</option>
              <option value="TEACHER">Teacher</option>
              <option value="STUDENT">Student</option>
            </select>
          </label>

          <label>
            <span>{role === "STUDENT" ? "Enrollment number" : "Email"}</span>
            <input
              type="text"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              autoComplete="off"
              required
            />
          </label>

          <label>
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password"
              required
              placeholder={
                role === "ADMIN" ? "Admin@BULC2026" :
                role === "TEACHER" ? "Admin@123456" :
                "Student@123456"
              }
            />
          </label>

          {error && (
            <div className="alert error">
              <AlertCircle size={16} /> {error}
            </div>
          )}

          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>

          <div className="muted" style={{ fontSize: 12, marginTop: 16, lineHeight: 1.6 }}>
            <strong>Test accounts:</strong><br />
            Admin — admin@bulc.edu.pk / Admin@BULC2026<br />
            Teacher — teacher001@bulc.edu.pk / Admin@123456<br />
            Student — BULC-1001 / Student@123456
          </div>
        </form>
      </div>
    </div>
  );
}