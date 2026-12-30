// Staff account management (Administrator only).

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type { StaffCreatePayload, StaffRole, StaffUser } from "../types";

const ROLE_LABELS: Record<StaffRole, string> = {
  administrator: "Administrator",
  receptionist: "Receptionist",
  technician: "Technician",
  approver: "Authorized Approver",
};

export default function Staff() {
  const { user: currentUser } = useAuth();
  const [staff, setStaff] = useState<StaffUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState<StaffCreatePayload>({
    username: "",
    full_name: "",
    role: "technician",
    password: "",
    designation: "",
    qualification: "",
    phone: "",
    email: "",
  });
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const [editing, setEditing] = useState<StaffUser | null>(null);
  const [resetTarget, setResetTarget] = useState<StaffUser | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const loadStaff = useCallback(async () => {
    if (currentUser?.role !== "administrator") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const items = await api.listStaff({
        q: query.trim() || undefined,
        role: roleFilter,
      });
      setStaff(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load staff accounts.");
    } finally {
      setLoading(false);
    }
  }, [currentUser?.role, query, roleFilter]);

  useEffect(() => {
    const t = setTimeout(() => void loadStaff(), 180);
    return () => clearTimeout(t);
  }, [loadStaff]);

  if (currentUser?.role !== "administrator") {
    return (
      <Layout title="Staff Management" subtitle="Administrator access required">
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
          Only administrators can view or manage staff accounts and role permissions.
        </div>
      </Layout>
    );
  }

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setModalError(null);
    try {
      const created = await api.createStaff(createForm);
      setShowCreate(false);
      setCreateForm({
        username: "",
        full_name: "",
        role: "technician",
        password: "",
        designation: "",
        qualification: "",
        phone: "",
        email: "",
      });
      setStatusMessage(`Created staff account ${created.username} (${created.staff_code}).`);
      await loadStaff();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Could not create staff user.");
    } finally {
      setSaving(false);
    }
  };

  const handleEditSave = async (e: FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setSaving(true);
    setModalError(null);
    try {
      const updated = await api.updateStaff(editing.id, {
        full_name: editing.full_name,
        role: editing.role,
        designation: editing.designation,
        qualification: editing.qualification,
        phone: editing.phone,
        email: editing.email,
        is_active: editing.is_active,
      });
      setEditing(null);
      setStatusMessage(`Updated ${updated.username}.`);
      await loadStaff();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Could not update staff account.");
    } finally {
      setSaving(false);
    }
  };

  const handlePasswordReset = async (e: FormEvent) => {
    e.preventDefault();
    if (!resetTarget) return;
    setSaving(true);
    setModalError(null);
    try {
      const res = await api.resetStaffPassword(resetTarget.id, newPassword);
      setResetTarget(null);
      setNewPassword("");
      setStatusMessage(res.message);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Layout
      title="Staff Management"
      subtitle="Manage laboratory staff accounts, roles, qualifications, and access status."
      actions={
        <button
          type="button"
          onClick={() => {
            setModalError(null);
            setShowCreate(true);
          }}
          className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
        >
          Add Staff Account
        </button>
      }
    >
      {statusMessage && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {statusMessage}
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="mb-5 flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by code, username, name, or designation..."
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none"
        />
        <select
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="all">All Roles</option>
          <option value="administrator">Administrator</option>
          <option value="receptionist">Receptionist</option>
          <option value="technician">Technician</option>
          <option value="approver">Authorized Approver</option>
        </select>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-4 py-3">Staff ID</th>
                <th className="px-4 py-3">Name &amp; Username</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Designation / Qualification</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    Loading staff directory...
                  </td>
                </tr>
              ) : staff.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No matching staff accounts.
                  </td>
                </tr>
              ) : (
                staff.map((member) => (
                  <tr key={member.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-navy-900">
                      {member.staff_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{member.full_name}</div>
                      <div className="font-mono text-xs text-slate-500">@{member.username}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-navy-900/10 px-2.5 py-0.5 text-xs font-semibold text-navy-900">
                        {ROLE_LABELS[member.role]}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      <div>{member.designation ?? "—"}</div>
                      {member.qualification && (
                        <div className="text-xs text-slate-500">{member.qualification}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          member.is_active
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {member.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setModalError(null);
                            setEditing(member);
                          }}
                          className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setModalError(null);
                            setNewPassword("");
                            setResetTarget(member);
                          }}
                          className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Reset Password
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Staff Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">Create Staff Account</h2>
            <form onSubmit={(e) => void handleCreate(e)} className="mt-4 space-y-3">
              {modalError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {modalError}
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Username *
                  </label>
                  <input
                    type="text"
                    required
                    value={createForm.username}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, username: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Role *
                  </label>
                  <select
                    value={createForm.role}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, role: e.target.value as StaffRole }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="technician">Technician</option>
                    <option value="receptionist">Receptionist</option>
                    <option value="approver">Authorized Approver</option>
                    <option value="administrator">Administrator</option>
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Full Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={createForm.full_name}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, full_name: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Designation
                  </label>
                  <input
                    type="text"
                    value={createForm.designation ?? ""}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, designation: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Qualification
                  </label>
                  <input
                    type="text"
                    value={createForm.qualification ?? ""}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, qualification: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Initial Password (min 6 chars) *
                  </label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={createForm.password}
                    onChange={(e) =>
                      setCreateForm((p) => ({ ...p, password: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
                >
                  {saving ? "Creating..." : "Create Staff"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Staff Modal */}
      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">
              Edit {editing.full_name} ({editing.staff_code})
            </h2>
            <form onSubmit={(e) => void handleEditSave(e)} className="mt-4 space-y-3">
              {modalError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {modalError}
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    value={editing.full_name}
                    onChange={(e) =>
                      setEditing((p) => (p ? { ...p, full_name: e.target.value } : null))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Role</label>
                  <select
                    value={editing.role}
                    onChange={(e) =>
                      setEditing((p) =>
                        p ? { ...p, role: e.target.value as StaffRole } : null
                      )
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="administrator">Administrator</option>
                    <option value="receptionist">Receptionist</option>
                    <option value="technician">Technician</option>
                    <option value="approver">Authorized Approver</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Status
                  </label>
                  <select
                    value={editing.is_active ? "active" : "inactive"}
                    onChange={(e) =>
                      setEditing((p) =>
                        p ? { ...p, is_active: e.target.value === "active" } : null
                      )
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="active">Active</option>
                    <option value="inactive">Inactive</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Designation
                  </label>
                  <input
                    type="text"
                    value={editing.designation ?? ""}
                    onChange={(e) =>
                      setEditing((p) => (p ? { ...p, designation: e.target.value } : null))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Qualification
                  </label>
                  <input
                    type="text"
                    value={editing.qualification ?? ""}
                    onChange={(e) =>
                      setEditing((p) => (p ? { ...p, qualification: e.target.value } : null))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
                >
                  {saving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Password Reset Modal */}
      {resetTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">
              Reset Password for @{resetTarget.username}
            </h2>
            <form onSubmit={(e) => void handlePasswordReset(e)} className="mt-4 space-y-3">
              {modalError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {modalError}
                </div>
              )}
              <input
                type="password"
                required
                minLength={6}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password (min 6 characters)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setResetTarget(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800"
                >
                  {saving ? "Updating..." : "Update Password"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </Layout>
  );
}
