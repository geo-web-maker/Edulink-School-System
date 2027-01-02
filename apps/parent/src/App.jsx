import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { ParentAuthProvider } from "@edulink/auth/parent"
import { BrandingProvider, ProtectedRoute, ThemeProvider, TopNavShell } from "@edulink/ui"
import ParentLoginPage from "@edulink/ui/login/parent"
import { apiClient } from "./lib/api.js"
import Updates from "@edulink/ui/updates"
import AppCenter from "@edulink/ui/app-center"
import NativeUpdateLifecycle from "./native/NativeUpdateLifecycle.jsx"
import { appConfig } from "./lib/config.js"
import SyncStatus from "./components/SyncStatus.jsx"
import ParentHome from "./routes/parent/Home.jsx"
import ParentResults from "./routes/parent/Results.jsx"
import ParentFees from "./routes/parent/Fees.jsx"
import ParentMessages from "./routes/parent/Messages.jsx"

const NAV = [{ to: "/home", label: "Home" }, { to: "/messages", label: "Messages" }, { to: "/app-center", label: "App Center" }]

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<ParentLoginPage />} />
      <Route path="/home" element={<ProtectedRoute role="parent"><TopNavShell items={NAV} title="EduLink Parent" syncStatus={<SyncStatus />}><ParentHome /></TopNavShell></ProtectedRoute>} />
      <Route path="/results/:studentId" element={<ProtectedRoute role="parent"><TopNavShell items={NAV} title="EduLink Parent" syncStatus={<SyncStatus />}><ParentResults /></TopNavShell></ProtectedRoute>} />
      <Route path="/fees/:studentId" element={<ProtectedRoute role="parent"><TopNavShell items={NAV} title="EduLink Parent" syncStatus={<SyncStatus />}><ParentFees /></TopNavShell></ProtectedRoute>} />
      <Route path="/messages" element={<ProtectedRoute role="parent"><TopNavShell items={NAV} title="EduLink Parent" syncStatus={<SyncStatus />}><ParentMessages /></TopNavShell></ProtectedRoute>} />
      <Route path="/app-center" element={<ProtectedRoute role="parent"><TopNavShell items={NAV} title="EduLink Parent" syncStatus={<SyncStatus />}><AppCenter /></TopNavShell></ProtectedRoute>} />
      <Route path="/" element={<Navigate to="/home" replace />} />
      <Route path="*" element={<Navigate to="/home" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <>
    <Updates app="parent" apiBaseUrl={appConfig.apiBaseUrl} client={apiClient} />
    <ParentAuthProvider apiClient={apiClient}>
      <ThemeProvider role="parent">
        <BrandingProvider apiBaseUrl={appConfig.apiBaseUrl} schoolSlug={appConfig.schoolSlug}>
          <BrowserRouter><NativeUpdateLifecycle /><AppRoutes /></BrowserRouter>
        </BrandingProvider>
      </ThemeProvider>
    </ParentAuthProvider>
    </>
  )
}
