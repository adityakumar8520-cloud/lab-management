// Patient directory: search, filter, inspect registration/visit/order history, edit, and record new visits.

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CalendarPlus,
  Edit3,
  Eye,
  History,
  Phone,
  Search,
  Trash2,
  UserPlus,
  X,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type {
  GenderType,
  PatientDetail,
  PatientSummary,
  PatientUpdatePayload,
  VisitType,
} from "../types";

const ORDER_STATUS_BADGE: Record<string, string> = {
  booked: "bg-sky-50 text-sky-700 border-sky-200",
  draft: "bg-amber-50 text-amber-700 border-amber-200",
  reviewed: "bg-indigo-50 text-indigo-700 border-indigo-200",
  approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
};

function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function Patients() {
  const { user } = useAuth();
  const isAdmin = user?.role === "administrator";
  const [searchParams, setSearchParams] = useSearchParams();

  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [genderFilter, setGenderFilter] = useState("All");
  const [todayOnly, setTodayOnly] = useState(() => searchParams.get("today") === "true");

  useEffect(() => {
    setTodayOnly(searchParams.get("today") === "true");
  }, [searchParams]);

  const [selectedPatient, setSelectedPatient] = useState<PatientDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [editingPatient, setEditingPatient] = useState<PatientDetail | null>(null);
  const [editForm, setEditForm] = useState<PatientUpdatePayload>({});
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const [visitType, setVisitType] = useState<VisitType>("Follow-up");
  const [visitDoctor, setVisitDoctor] = useState("");
  const [visitNotes, setVisitNotes] = useState("");
  const [visitSaving, setVisitSaving] = useState(false);
  const [visitMessage, setVisitMessage] = useState<string | null>(null);

  const fetchPatients = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listPatients({
        q: query.trim() || undefined,
        gender: genderFilter,
        registered_today: todayOnly,
      });
      setPatients(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load patients.");
    } finally {
      setLoading(false);
    }
  }, [query, genderFilter, todayOnly]);

  useEffect(() => {
    const timer = setTimeout(() => {
      void fetchPatients();
    }, 200);
    return () => clearTimeout(timer);
  }, [fetchPatients]);

  const openPatientDetail = useCallback(
    async (patientId: number) => {
      setDetailLoading(true);
      setVisitMessage(null);
      try {
        const detail = await api.getPatient(patientId);
        setSelectedPatient(detail);
        setVisitDoctor(detail.referring_doctor ?? "");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load patient details.");
      } finally {
        setDetailLoading(false);
      }
    },
    []
  );

  // Support deep link /patients?selected=<id> from Dashboard or Registration
  useEffect(() => {
    const selectedParam = searchParams.get("selected");
    if (selectedParam) {
      const id = Number(selectedParam);
      if (Number.isInteger(id) && id > 0) {
        void openPatientDetail(id);
      }
    }
  }, [searchParams, openPatientDetail]);

  const handleDeletePatient = async (patient: PatientSummary) => {
    const confirmed = window.confirm(
      `Delete patient "${patient.full_name}" (${patient.patient_code}) and all their visits, orders, samples, and reports? This cannot be undone.`
    );
    if (!confirmed) return;
    setError(null);
    try {
      await api.deletePatient(patient.id);
      if (selectedPatient?.id === patient.id) {
        setSelectedPatient(null);
      }
      await fetchPatients();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not delete patient."
      );
    }
  };

  const closeDetail = () => {
    setSelectedPatient(null);
    if (searchParams.has("selected")) {
      searchParams.delete("selected");
      setSearchParams(searchParams, { replace: true });
    }
  };

  const openEditModal = async (patientId: number) => {
    setEditError(null);
    try {
      const detail = await api.getPatient(patientId);
      setEditingPatient(detail);
      setEditForm({
        full_name: detail.full_name,
        date_of_birth: detail.date_of_birth ?? "",
        age_years: detail.age_years ?? detail.display_age ?? undefined,
        gender: detail.gender,
        phone: detail.phone,
        email: detail.email ?? "",
        address: detail.address ?? "",
        referring_doctor: detail.referring_doctor ?? "",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load patient for editing.");
    }
  };

  const handleEditSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!editingPatient) return;
    setEditSaving(true);
    setEditError(null);

    try {
      const payload: PatientUpdatePayload = {
        full_name: editForm.full_name,
        gender: editForm.gender,
        phone: editForm.phone,
        date_of_birth: editForm.date_of_birth ? editForm.date_of_birth : null,
        age_years:
          editForm.age_years !== undefined && editForm.age_years !== null
            ? Number(editForm.age_years)
            : null,
        email: editForm.email || null,
        address: editForm.address || null,
        referring_doctor: editForm.referring_doctor || null,
      };
      const updated = await api.updatePatient(editingPatient.id, payload);
      setEditingPatient(null);
      if (selectedPatient?.id === updated.id) {
        setSelectedPatient(updated);
      }
      await fetchPatients();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Could not update patient.");
    } finally {
      setEditSaving(false);
    }
  };

  const handleRecordVisit = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedPatient) return;
    setVisitSaving(true);
    setVisitMessage(null);
    try {
      const visit = await api.createPatientVisit(selectedPatient.id, {
        visit_type: visitType,
        referring_doctor: visitDoctor.trim() || null,
        notes: visitNotes.trim() || null,
      });
      setVisitNotes("");
      setVisitMessage(`Recorded new visit ${visit.visit_code}.`);
      await openPatientDetail(selectedPatient.id);
      await fetchPatients();
    } catch (err) {
      setVisitMessage(
        err instanceof Error ? err.message : "Could not record new visit."
      );
    } finally {
      setVisitSaving(false);
    }
  };

  return (
    <Layout
      title={todayOnly ? "Patients — Today's Registrations" : "Patients"}
      subtitle={
        todayOnly
          ? "Filtered to patients registered today."
          : "Search registered patients, inspect visit & test order history, and manage records."
      }
      actions={
        <div className="flex items-center gap-2">
          <Link
            to="/"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Dashboard
          </Link>
          <Link
            to="/registration"
            className="inline-flex items-center gap-2 rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            <UserPlus className="h-4 w-4" />
            New Registration
          </Link>
        </div>
      }
    >
      {todayOnly && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-teal-200 bg-teal-50 px-4 py-2.5 text-sm text-teal-900">
          <span className="font-medium">
            Filter active: Showing patients registered today only.
          </span>
          <button
            type="button"
            onClick={() => {
              setTodayOnly(false);
              searchParams.delete("today");
              setSearchParams(searchParams, { replace: true });
            }}
            className="rounded-md border border-teal-300 bg-white px-3 py-1 text-xs font-semibold text-teal-800 hover:bg-teal-100"
          >
            Clear Filter (Show All)
          </button>
        </div>
      )}
      {/* Search & Filter Bar */}
      <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by Patient ID (P-0001), name, phone, email, or doctor..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              value={genderFilter}
              onChange={(e) => setGenderFilter(e.target.value)}
              aria-label="Filter by gender"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-teal-500 focus:outline-none"
            >
              <option value="All">All Genders</option>
              <option value="Male">Male</option>
              <option value="Female">Female</option>
              <option value="Other">Other</option>
            </select>

            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50">
              <input
                type="checkbox"
                checked={todayOnly}
                onChange={(e) => {
                  const checked = e.target.checked;
                  setTodayOnly(checked);
                  if (checked) {
                    searchParams.set("today", "true");
                  } else {
                    searchParams.delete("today");
                  }
                  setSearchParams(searchParams, { replace: true });
                }}
                className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
              />
              <span>Registered Today</span>
            </label>

            <span className="text-xs font-medium text-slate-500">
              {total} {total === 1 ? "patient" : "patients"}
            </span>
          </div>
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Patients Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Patient ID</th>
                <th className="px-4 py-3">Full Name</th>
                <th className="px-4 py-3">Age / Gender</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">Referring Doctor</th>
                <th className="px-4 py-3">Visits / Orders</th>
                <th className="px-4 py-3">Registered</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    Loading patient records...
                  </td>
                </tr>
              ) : patients.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    No matching patients found. Try adjusting your search or register a new patient.
                  </td>
                </tr>
              ) : (
                patients.map((patient) => (
                  <tr key={patient.id} className="hover:bg-slate-50/80">
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-semibold text-navy-900">
                      {patient.patient_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{patient.full_name}</div>
                      {patient.email && (
                        <div className="text-xs text-slate-500">{patient.email}</div>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      {patient.display_age !== null ? `${patient.display_age} yrs` : "—"} ·{" "}
                      {patient.gender}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      <span className="inline-flex items-center gap-1.5">
                        <Phone className="h-3.5 w-3.5 text-slate-400" />
                        {patient.phone}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {patient.referring_doctor ?? "Self / Walk-in"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span className="inline-flex items-center rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-medium text-teal-700">
                        {patient.visit_count} visit{patient.visit_count === 1 ? "" : "s"}
                      </span>
                      <span className="ml-1.5 inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                        {patient.order_count} order{patient.order_count === 1 ? "" : "s"}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {formatDateTime(patient.created_at)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void openPatientDetail(patient.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          History
                        </button>
                        <button
                          type="button"
                          onClick={() => void openEditModal(patient.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        {isAdmin && (
                          <button
                            type="button"
                            onClick={() => void handleDeletePatient(patient)}
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Patient Detail & Visit History Modal */}
      {(selectedPatient || detailLoading) && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white shadow-xl">
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
              <div>
                <div className="text-xs font-semibold uppercase tracking-wide text-teal-700">
                  {selectedPatient?.patient_code ?? "Loading..."}
                </div>
                <h2 className="text-lg font-bold text-navy-900">
                  {selectedPatient?.full_name ?? "Patient Record"}
                </h2>
              </div>
              <button
                type="button"
                onClick={closeDetail}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close patient details"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {detailLoading || !selectedPatient ? (
              <div className="p-8 text-center text-sm text-slate-500">
                Loading patient history...
              </div>
            ) : (
              <div className="space-y-6 p-6">
                {/* Demographics */}
                <div className="grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-3">
                  <div>
                    <div className="text-xs text-slate-500">Age / Gender</div>
                    <div className="font-medium text-slate-900">
                      {selectedPatient.display_age ?? "—"} yrs · {selectedPatient.gender}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Phone</div>
                    <div className="font-medium text-slate-900">{selectedPatient.phone}</div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Referring Doctor</div>
                    <div className="font-medium text-slate-900">
                      {selectedPatient.referring_doctor ?? "Self / Walk-in"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Email</div>
                    <div className="font-medium text-slate-900">
                      {selectedPatient.email ?? "—"}
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <div className="text-xs text-slate-500">Address</div>
                    <div className="font-medium text-slate-900">
                      {selectedPatient.address ?? "—"}
                    </div>
                  </div>
                </div>

                {/* Record New Visit for Returning Patient */}
                <form
                  onSubmit={(e) => void handleRecordVisit(e)}
                  className="rounded-xl border border-teal-200 bg-teal-50/40 p-4"
                >
                  <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-navy-900">
                    <CalendarPlus className="h-4 w-4 text-teal-700" />
                    Record New Visit (Same Patient ID: {selectedPatient.patient_code})
                  </div>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <select
                      value={visitType}
                      onChange={(e) => setVisitType(e.target.value as VisitType)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="Follow-up">Follow-up</option>
                      <option value="Walk-in">Walk-in</option>
                      <option value="Home Collection">Home Collection</option>
                      <option value="Doctor Referral">Doctor Referral</option>
                    </select>
                    <input
                      type="text"
                      value={visitDoctor}
                      onChange={(e) => setVisitDoctor(e.target.value)}
                      placeholder="Referring doctor (optional)"
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <input
                      type="text"
                      value={visitNotes}
                      onChange={(e) => setVisitNotes(e.target.value)}
                      placeholder="Visit notes (optional)"
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="mt-3 flex items-center justify-between gap-3">
                    <span className="text-xs text-teal-800">{visitMessage ?? ""}</span>
                    <button
                      type="submit"
                      disabled={visitSaving}
                      className="rounded-lg bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
                    >
                      {visitSaving ? "Saving..." : "Add Visit"}
                    </button>
                  </div>
                </form>

                {/* Visit History */}
                <div>
                  <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-navy-900">
                    <History className="h-4 w-4 text-teal-600" />
                    Visit History ({selectedPatient.visits.length})
                  </h3>
                  {selectedPatient.visits.length === 0 ? (
                    <p className="text-sm text-slate-500">No visits recorded yet.</p>
                  ) : (
                    <div className="divide-y divide-slate-200 rounded-xl border border-slate-200">
                      {selectedPatient.visits.map((visit) => (
                        <div
                          key={visit.id}
                          className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
                        >
                          <div>
                            <span className="font-mono text-xs font-semibold text-navy-900">
                              {visit.visit_code}
                            </span>
                            <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                              {visit.visit_type}
                            </span>
                            {visit.notes && (
                              <div className="mt-0.5 text-xs text-slate-500">{visit.notes}</div>
                            )}
                          </div>
                          <div className="text-right text-xs text-slate-500">
                            <div>{formatDateTime(visit.visit_date)}</div>
                            {visit.referring_doctor && <div>{visit.referring_doctor}</div>}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Previous Test Orders */}
                <div>
                  <h3 className="mb-2 text-sm font-semibold text-navy-900">
                    Previous Test Orders ({selectedPatient.orders.length})
                  </h3>
                  {selectedPatient.orders.length === 0 ? (
                    <p className="text-sm text-slate-500">
                      No test orders yet. Test booking will connect here in Phase 4.
                    </p>
                  ) : (
                    <div className="divide-y divide-slate-200 rounded-xl border border-slate-200">
                      {selectedPatient.orders.map((order) => (
                        <div
                          key={order.id}
                          className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
                        >
                          <div>
                            <span className="font-mono text-xs font-semibold text-navy-900">
                              {order.order_code}
                            </span>
                            {order.report_code && (
                              <span className="ml-2 font-mono text-xs text-teal-700">
                                ({order.report_code})
                              </span>
                            )}
                            <span className="ml-3 text-xs text-slate-500">
                              {formatDateTime(order.created_at)}
                            </span>
                            {order.test_names.length > 0 && (
                              <div className="mt-0.5 text-xs text-slate-700">
                                Tests: {order.test_names.join(", ")} · INR{" "}
                                {order.total_amount.toFixed(2)}
                              </div>
                            )}
                          </div>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                              ORDER_STATUS_BADGE[order.status] ??
                              "border-slate-200 bg-slate-100 text-slate-700"
                            }`}
                          >
                            {order.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Edit Patient Modal */}
      {editingPatient && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-xl rounded-2xl bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <div className="text-xs font-semibold text-teal-700">
                  {editingPatient.patient_code}
                </div>
                <h2 className="text-lg font-bold text-navy-900">Edit Patient Information</h2>
              </div>
              <button
                type="button"
                onClick={() => setEditingPatient(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
                aria-label="Close edit modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={(e) => void handleEditSubmit(e)} className="space-y-4 p-6">
              {editError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                  {editError}
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Full Name
                  </label>
                  <input
                    type="text"
                    required
                    value={editForm.full_name ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, full_name: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Phone Number
                  </label>
                  <input
                    type="text"
                    required
                    value={editForm.phone ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, phone: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Gender
                  </label>
                  <select
                    value={editForm.gender ?? "Male"}
                    onChange={(e) =>
                      setEditForm((prev) => ({
                        ...prev,
                        gender: e.target.value as GenderType,
                      }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Date of Birth
                  </label>
                  <input
                    type="date"
                    value={editForm.date_of_birth ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, date_of_birth: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Age (Years)
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={130}
                    value={editForm.age_years ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({
                        ...prev,
                        age_years: e.target.value ? Number(e.target.value) : null,
                      }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Email (Optional)
                  </label>
                  <input
                    type="email"
                    value={editForm.email ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, email: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Referring Doctor
                  </label>
                  <input
                    type="text"
                    value={editForm.referring_doctor ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, referring_doctor: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Address
                  </label>
                  <input
                    type="text"
                    value={editForm.address ?? ""}
                    onChange={(e) =>
                      setEditForm((prev) => ({ ...prev, address: e.target.value }))
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-3 border-t border-slate-200 pt-4">
                <button
                  type="button"
                  onClick={() => setEditingPatient(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editSaving}
                  className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
                >
                  {editSaving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </Layout>
  );
}
