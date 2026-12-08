import { type FormEvent, useState } from "react";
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
    try {
      await login(role, identifier.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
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

        <form className="login-form" onSubmit={submit}>
          <h2>Sign in</h2>
          <p className="muted">Access your scheduling portal</p>

          <label>
            <span>Role</span>
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="ADMIN">Administrator</option>
              <option value="TEACHER">Teacher</option>
              <option value="STUDENT">Student</option>
            </select>
          </label>

          <label>
            <span>{role === "STUDENT" ? "Enrollment number" : "Email"}</span>
            <input
              type={role === "STUDENT" ? "text" : "email"}
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              autoComplete="username"
              required
            />
          </label>

          <label>
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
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
        </form>
      </div>
    </div>
  );
}
