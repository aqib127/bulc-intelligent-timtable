import "./App.css";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import type { ReactNode } from "react";
import { AuthProvider, useAuth } from "./lib/auth";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Schedules from "./pages/Schedules";
import TeacherDashboard from "./pages/TeacherDashboard";
import StudentDashboard from "./pages/StudentDashboard";
import DepartmentsPage from "./pages/DepartmentsPage";
import CoursesPage from "./pages/CoursesPage";
import TeachersPage from "./pages/TeachersPage";
import RoomsPage from "./pages/RoomsPage";
import SectionsPage from "./pages/SectionsPage";
import DataImport from "./pages/DataImport";
import ExtraClassesPage from "./pages/ExtraClassesPage";

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="boot-screen">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

/** Only ADMIN can view the wrapped page; others are redirected home. */
function AdminOnly({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (user?.role !== "ADMIN") return <Navigate to="/" replace />;
  return <>{children}</>;
}

/** ADMIN or TEACHER can view the wrapped page; students redirected home. */
function AdminOrTeacher({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (user?.role !== "ADMIN" && user?.role !== "TEACHER") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function RoleHome() {
  const { user } = useAuth();
  if (user?.role === "TEACHER") return <TeacherDashboard />;
  if (user?.role === "STUDENT") return <StudentDashboard />;
  return <Dashboard />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            element={
              <Protected>
                <Layout />
              </Protected>
            }
          >
            {/* Home — role-specific dashboard */}
            <Route index element={<RoleHome />} />

            {/* Admin-only: scheduling, catalogue management, imports */}
            <Route
              path="/schedules"
              element={<AdminOnly><Schedules /></AdminOnly>}
            />
            <Route
              path="/schedules/:id"
              element={<AdminOnly><Schedules /></AdminOnly>}
            />
            <Route
              path="/departments"
              element={<AdminOnly><DepartmentsPage /></AdminOnly>}
            />
            <Route
              path="/courses"
              element={<AdminOnly><CoursesPage /></AdminOnly>}
            />
            <Route
              path="/teachers"
              element={<AdminOnly><TeachersPage /></AdminOnly>}
            />
            <Route
              path="/rooms"
              element={<AdminOnly><RoomsPage /></AdminOnly>}
            />
            <Route
              path="/sections"
              element={<AdminOnly><SectionsPage /></AdminOnly>}
            />
            <Route
              path="/data-import"
              element={<AdminOnly><DataImport /></AdminOnly>}
            />

            {/* Admin + Teacher: extra class requests */}
            <Route
              path="/extra-classes"
              element={<AdminOrTeacher><ExtraClassesPage /></AdminOrTeacher>}
            />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}