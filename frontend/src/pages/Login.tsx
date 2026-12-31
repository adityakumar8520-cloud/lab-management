// Staff-only authentication screen (patients do not have accounts).

import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { LabSettingPublic } from "../types";

const DEMO_ACCOUNTS = [
  { label: "Administrator", username: "admin", pass: "Admin@123" },
  { label: "Receptionist", username: "reception", pass: "Recep@123" },
  { label: "Technician", username: "tech", pass: "Tech@123" },
  { label: "Approver", username: "approver", pass: "Approve@123" },
];

export default function Login() {
  const { user, login } = useAuth();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from ?? "/";

  const [branding, setBranding] = useState<LabSettingPublic | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api.getPublicLabBranding().then(setBranding).catch(() => {});
  }, []);

  if (user) {
    return <Navigate to={fromPath} replace />;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(username, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-navy-800 bg-white p-8 shadow-xl">
        <div className="border-b border-slate-200 pb-5">
          {branding?.logo_data_url && (
            <img
              src={branding.logo_data_url}
              alt={branding.lab_name}
              className="mb-3 h-12 w-auto object-contain"
            />
          )}
          <div className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            Staff Portal
          </div>
          <h1 className="mt-1 text-2xl font-bold text-navy-900">
            {branding?.lab_name?.trim() || "Laboratory Management System"}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {branding?.tagline?.trim() || "Authorized laboratory staff sign in"}
          </p>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Staff Username
            </label>
            <input
              type="text"
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. admin, reception, tech"
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
          >
            {submitting ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-200 pt-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Local Testing Accounts (Quick Fill)
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {DEMO_ACCOUNTS.map((acct) => (
              <button
                key={acct.username}
                type="button"
                onClick={() => {
                  setUsername(acct.username);
                  setPassword(acct.pass);
                }}
                className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left text-xs hover:border-teal-400 hover:bg-teal-50"
              >
                <div className="font-semibold text-navy-900">{acct.label}</div>
                <div className="font-mono text-[11px] text-slate-600">{acct.username}</div>
              </button>
            ))}
          </div>
          <p className="mt-3 text-[11px] text-slate-500">
            Staff access only. Patients do not have login accounts or portal access.
          </p>
        </div>
      </div>
    </div>
  );
}
