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
import SchoolEnrollment from "./routes/admin/SchoolEnrollment"

// Guide S3 auth flow table, reproduced as routing:
//   superadmin -> /admin/* (+ school enrollment)
//   admin      -> /admin/* (school-scoped)
//   teacher    -> /teacher/*
//   parent     -> /parent/*
// Client-side route guards are UX only (S9 rule #1) -- every screen's
// data still comes from an endpoint that independently checks role.

const PARENT_NAV = [
  { to: "/parent/home", label: "Home" },
]
const TEACHER_NAV = [
  { to: "/teacher/marks", label: "Marks" },
  { to: "/teacher/notes", label: "Notes" },
  { to: "/teacher/profile", label: "Profile" },
]

function AdminNav() {
  const { user } = useAuth()
  const items = [
    { to: "/admin/dashboard", label: "Dashboard" },
    { to: "/admin/students", label: "Students" },
    { to: "/admin/teachers", label: "Teachers" },
    { to: "/admin/submissions", label: "Submissions" },
    { to: "/admin/settings", label: "Settings" },
  ]
  // Guide S12: superadmin = admin role with school-enrollment access,
  // full Admin set plus cross-school scope.
  if (user?.is_superadmin) items.push({ to: "/admin/enrollment", label: "Enrollment" })
  return items
}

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

      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}

function AdminShell() {
  const items = AdminNav()
  return (
    <SidebarShell items={items} title="EduLink Admin">
      <Routes>
        <Route path="dashboard" element={<AdminDashboard />} />
        <Route path="students" element={<AdminStudents />} />
        <Route path="teachers" element={<AdminTeachers />} />
        <Route path="submissions" element={<AdminSubmissions />} />
        <Route path="settings" element={<AdminSettings />} />
        <Route path="enrollment" element={<SchoolEnrollment />} />
        <Route path="*" element={<Navigate to="dashboard" replace />} />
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
