// Root application router with staff authentication protection.

import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Billing from "./pages/Billing";
import Dashboard from "./pages/Dashboard";
import Login from "./pages/Login";
import Patients from "./pages/Patients";
import PhoneUpload from "./pages/PhoneUpload";
import PlaceholderPage from "./pages/PlaceholderPage";
import PublicReport from "./pages/PublicReport";
import Registration from "./pages/Registration";
import Reports from "./pages/Reports";
import Results from "./pages/Results";
import Samples from "./pages/Samples";
import Settings from "./pages/Settings";
import Staff from "./pages/Staff";
import TestManagement from "./pages/TestManagement";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying staff session...
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <>{children}</>;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/r/:token" element={<PublicReport />} />
          <Route path="/u/:token" element={<PhoneUpload />} />

          <Route
            path="/"
            element={
              <RequireAuth>
                <Dashboard />
              </RequireAuth>
            }
          />
          <Route
            path="/patients"
            element={
              <RequireAuth>
                <Patients />
              </RequireAuth>
            }
          />
          <Route
            path="/registration"
            element={
              <RequireAuth>
                <Registration />
              </RequireAuth>
            }
          />
          <Route
            path="/staff"
            element={
              <RequireAuth>
                <Staff />
              </RequireAuth>
            }
          />
          <Route
            path="/settings"
            element={
              <RequireAuth>
                <Settings />
              </RequireAuth>
            }
          />

          <Route
            path="/tests"
            element={
              <RequireAuth>
                <TestManagement />
              </RequireAuth>
            }
          />
          <Route
            path="/samples"
            element={
              <RequireAuth>
                <Samples />
              </RequireAuth>
            }
          />
          <Route
            path="/results"
            element={
              <RequireAuth>
                <Results />
              </RequireAuth>
            }
          />
          <Route
            path="/reports"
            element={
              <RequireAuth>
                <Reports />
              </RequireAuth>
            }
          />
          <Route
            path="/billing"
            element={
              <RequireAuth>
                <Billing />
              </RequireAuth>
            }
          />
          <Route
            path="/analytics"
            element={
              <RequireAuth>
                <PlaceholderPage
                  title="Analytics & LabPulse AI"
                  phase="Stage 6"
                  description="Business analytics, historical result comparison, OCR report digitization, and the optional LabPulse AI assistant."
                  plannedFeatures={[
                    "Registrations, revenue & referral analytics",
                    "OCR draft report digitization",
                    "Historical result comparison & trends",
                    "Natural-language staff assistant",
                  ]}
                />
              </RequireAuth>
            }
          />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
