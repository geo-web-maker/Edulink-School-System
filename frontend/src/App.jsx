import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { AuthProvider, useAuth } from "./lib/auth"
import { BrandingProvider } from "./lib/branding"
import ProtectedRoute from "./components/ProtectedRoute"
import SidebarShell from "./components/shell/SidebarShell"
import TopNavShell from "./components/shell/TopNavShell"

import LoginPage from "./routes/LoginPage"
import SuperadminLoginPage from "./routes/SuperadminLoginPage"

import ParentHome from "./routes/parent/Home"
import ParentResults from "./routes/parent/Results"
import ParentFees from "./routes/parent/Fees"

import TeacherMarks from "./routes/teacher/Marks"
import TeacherNotes from "./routes/teacher/Notes"
import TeacherProfile from "./routes/teacher/Profile"

import AdminDashboard from "./routes/admin/Dashboard"
import AdminStudents from "./routes/admin/Students"
import AdminTeachers from "./routes/admin/Teachers"
import AdminSubmissions from "./routes/admin/Submissions"
import AdminSettings from "./routes/admin/Settings"
import SuperadminSchools from "./routes/superadmin/Schools"

// Guide S3 auth flow table, reproduced as routing:
//   superadmin -> /superadmin/* (own shell -- provisioning/oversight only)
//   admin      -> /admin/* (school-scoped, incl. impersonated superadmin sessions)
//   teacher    -> /teacher/*
//   parent     -> /parent/*
// Client-side route guards are UX only (S9 rule #1) -- every screen's
// data still comes from an endpoint that independently checks role.
//
// Guide-driven split: superadmin no longer shares AdminShell/AdminNav with
// school admin (that "admin + one Enrollment tab" shape was the bug --
// see chat history). Superadmin's own shell only has schools/provisioning
// pages; to touch a specific school's Students/Teachers/Submissions/
// Settings it impersonates that school's admin account (Schools.jsx
// "View as admin"), landing in the *same* /admin/* shell a real admin uses.

const PARENT_NAV = [
  { to: "/parent/home", label: "Home" },
]
const TEACHER_NAV = [
  { to: "/teacher/marks", label: "Marks" },
  { to: "/teacher/notes", label: "Notes" },
  { to: "/teacher/profile", label: "Profile" },
]
const ADMIN_NAV = [
  { to: "/admin/dashboard", label: "Dashboard" },
  { to: "/admin/students", label: "Students" },
  { to: "/admin/teachers", label: "Teachers" },
  { to: "/admin/submissions", label: "Submissions" },
  { to: "/admin/settings", label: "Settings" },
]
const SUPERADMIN_NAV = [
  { to: "/superadmin/schools", label: "Schools" },
]

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/superadmin-login" element={<SuperadminLoginPage />} />

      <Route
        path="/parent/*"
        element={
          <ProtectedRoute role="parent">
            <TopNavShell items={PARENT_NAV} title="EduLink">
              <Routes>
                <Route path="home" element={<ParentHome />} />
                <Route path="results/:studentId" element={<ParentResults />} />
                <Route path="fees/:studentId" element={<ParentFees />} />
                <Route path="*" element={<Navigate to="home" replace />} />
              </Routes>
            </TopNavShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/teacher/*"
        element={
          <ProtectedRoute role="teacher">
            <SidebarShell items={TEACHER_NAV} title="EduLink Teacher">
              <Routes>
                <Route path="marks" element={<TeacherMarks />} />
                <Route path="notes" element={<TeacherNotes />} />
                <Route path="profile" element={<TeacherProfile />} />
                <Route path="*" element={<Navigate to="marks" replace />} />
              </Routes>
            </SidebarShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/admin/*"
        element={
          <ProtectedRoute role="admin">
            <AdminShell />
          </ProtectedRoute>
        }
      />

      <Route
        path="/superadmin/*"
        element={
          <ProtectedRoute role="superadmin">
            <SuperadminShell />
          </ProtectedRoute>
        }
      />

      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}

function AdminShell() {
  const { user } = useAuth()
  return (
    <SidebarShell items={ADMIN_NAV} title="EduLink Admin" banner={user?.impersonated_by ? `Viewing as ${user.school_name || "this school"} (superadmin session)` : null}>
      <Routes>
        <Route path="dashboard" element={<AdminDashboard />} />
        <Route path="students" element={<AdminStudents />} />
        <Route path="teachers" element={<AdminTeachers />} />
        <Route path="submissions" element={<AdminSubmissions />} />
        <Route path="settings" element={<AdminSettings />} />
        <Route path="*" element={<Navigate to="dashboard" replace />} />
      </Routes>
    </SidebarShell>
  )
}

function SuperadminShell() {
  return (
    <SidebarShell items={SUPERADMIN_NAV} title="EduLink Superadmin">
      <Routes>
        <Route path="schools" element={<SuperadminSchools />} />
        <Route path="*" element={<Navigate to="schools" replace />} />
      </Routes>
    </SidebarShell>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <BrandingProvider>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </BrandingProvider>
    </BrowserRouter>
  )
}
