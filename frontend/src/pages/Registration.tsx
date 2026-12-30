// Patient Registration & Returning-Patient Visit Booking with searchable Doctor & Multi-Test dropdowns.

import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { api, ApiError } from "../api/client";
import DoctorSelect from "../components/DoctorSelect";
import Layout from "../components/Layout";
import TestMultiSelect from "../components/TestMultiSelect";
import type {
  Doctor,
  GenderType,
  PatientDetail,
  PatientDuplicateMatch,
  PatientSummary,
  TestItem,
  VisitType,
} from "../types";

export default function Registration() {
  // Returning patient quick search
  const [lookupQuery, setLookupQuery] = useState("");
  const [lookupResults, setLookupResults] = useState<PatientSummary[]>([]);
  const [lookupLoading, setLookupLoading] = useState(false);

  // Registration form fields
  const [fullName, setFullName] = useState("");
  const [ageMode, setAgeMode] = useState<"dob" | "age">("dob");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [ageYears, setAgeYears] = useState("");
  const [gender, setGender] = useState<GenderType>("Male");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");

  // Doctor & Multi-Test Selection
  const [doctorId, setDoctorId] = useState<number | null>(null);
  const [selectedDoctor, setSelectedDoctor] = useState<Doctor | null>(null);
  const [selectedTests, setSelectedTests] = useState<TestItem[]>([]);

  const [visitType, setVisitType] = useState<VisitType>("Walk-in");
  const [visitNotes, setVisitNotes] = useState("");

  // Duplicate & submission state
  const [duplicates, setDuplicates] = useState<PatientDuplicateMatch[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registeredPatient, setRegisteredPatient] = useState<PatientDetail | null>(null);
  const [visitSuccess, setVisitSuccess] = useState<{
    message: string;
    patientId: number;
    reportCode?: string | null;
    totalAmount?: number;
  } | null>(null);

  useEffect(() => {
    const trimmed = lookupQuery.trim();
    if (trimmed.length < 2) {
      setLookupResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      setLookupLoading(true);
      try {
        const res = await api.listPatients({ q: trimmed, limit: 6 });
        setLookupResults(res.items);
      } catch {
        setLookupResults([]);
      } finally {
        setLookupLoading(false);
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [lookupQuery]);

  useEffect(() => {
    const digits = phone.replace(/\D/g, "");
    if (fullName.trim().length < 3 || digits.length < 7) {
      setDuplicates([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await api.checkDuplicatePatient({
          full_name: fullName.trim(),
          phone: digits,
          date_of_birth: ageMode === "dob" && dateOfBirth ? dateOfBirth : null,
          gender,
        });
        setDuplicates(res.matches);
      } catch {
        // Backend validates on submit as well
      }
    }, 350);
    return () => clearTimeout(timer);
  }, [fullName, phone, dateOfBirth, ageMode, gender]);

  const resetForm = () => {
    setFullName("");
    setDateOfBirth("");
    setAgeYears("");
    setGender("Male");
    setPhone("");
    setEmail("");
    setAddress("");
    setDoctorId(null);
    setSelectedDoctor(null);
    setSelectedTests([]);
    setVisitType("Walk-in");
    setVisitNotes("");
    setDuplicates([]);
    setError(null);
  };

  const submitRegistration = async (allowDuplicate: boolean) => {
    setSubmitting(true);
    setError(null);
    setVisitSuccess(null);

    try {
      const created = await api.registerPatient({
        full_name: fullName.trim(),
        date_of_birth: ageMode === "dob" && dateOfBirth ? dateOfBirth : null,
        age_years: ageMode === "age" && ageYears ? Number(ageYears) : null,
        gender,
        phone: phone.trim(),
        email: email.trim() || null,
        address: address.trim() || null,
        doctor_id: doctorId,
        referring_doctor: selectedDoctor
          ? selectedDoctor.full_name
          : "Walk-in / Self-referred",
        create_initial_visit: true,
        visit_type: doctorId ? "Doctor Referral" : visitType,
        visit_notes: visitNotes.trim() || null,
        test_ids: selectedTests.map((t) => t.id),
        allow_duplicate: allowDuplicate,
      });
      setRegisteredPatient(created);
      resetForm();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.matches) {
        setDuplicates(err.matches);
      }
      setError(err instanceof Error ? err.message : "Could not register patient.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submitRegistration(false);
  };

  const handleRecordExistingVisit = async (patient: {
    id: number;
    patient_code: string;
    full_name: string;
  }) => {
    setSubmitting(true);
    setError(null);
    setRegisteredPatient(null);
    try {
      const visit = await api.createPatientVisit(patient.id, {
        doctor_id: doctorId,
        referring_doctor: selectedDoctor
          ? selectedDoctor.full_name
          : "Walk-in / Self-referred",
        visit_type: doctorId
          ? "Doctor Referral"
          : visitType === "Walk-in"
            ? "Follow-up"
            : visitType,
        notes: visitNotes.trim() || null,
        test_ids: selectedTests.map((t) => t.id),
      });
      setVisitSuccess({
        message: `Visit ${visit.visit_code} recorded for ${patient.full_name} (${patient.patient_code}).`,
        patientId: patient.id,
        reportCode: visit.report_code,
        totalAmount: visit.total_amount,
      });
      setSelectedTests([]);
      setDuplicates([]);
      setLookupQuery("");
      setLookupResults([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record visit.");
    } finally {
      setSubmitting(false);
    }
  };

  const latestOrder = registeredPatient?.orders[0];

  return (
    <Layout
      title="Patient Registration"
      subtitle="Register new patients or start a returning visit with referring doctor and multi-test booking."
      actions={
        <div className="flex items-center gap-2">
          <Link
            to="/"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Dashboard
          </Link>
          <Link
            to="/patients"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Patient Directory
          </Link>
        </div>
      }
    >
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left: Main Registration & Test Selection Form */}
        <div className="space-y-5 lg:col-span-2">
          {registeredPatient && (
            <div className="rounded-lg border border-emerald-300 bg-emerald-50 p-4 text-sm text-emerald-950">
              <div className="font-bold text-emerald-900">
                Registration Confirmed — {registeredPatient.full_name}
              </div>
              <div className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
                <div>
                  Patient ID:{" "}
                  <span className="font-mono font-bold">{registeredPatient.patient_code}</span>
                </div>
                <div>
                  Visit ID:{" "}
                  <span className="font-mono font-bold">
                    {registeredPatient.visits[0]?.visit_code ?? "VIS-0001"}
                  </span>
                </div>
                {latestOrder && (
                  <>
                    <div>
                      Order / Report ID:{" "}
                      <span className="font-mono font-bold">
                        {latestOrder.order_code} / {latestOrder.report_code ?? "Pending"}
                      </span>
                    </div>
                    <div>
                      Tests &amp; Charges:{" "}
                      <span className="font-semibold">
                        {latestOrder.test_names.length} test(s) · INR{" "}
                        {latestOrder.total_amount.toFixed(2)}
                      </span>
                    </div>
                  </>
                )}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <Link
                  to={`/patients?selected=${registeredPatient.id}`}
                  className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                >
                  Open Patient History
                </Link>
                {latestOrder && (
                  <Link
                    to={`/reports?q=${latestOrder.report_code ?? latestOrder.order_code}`}
                    className="rounded-md border border-emerald-400 bg-white px-3 py-1.5 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                  >
                    View Order / Report
                  </Link>
                )}
                <button
                  type="button"
                  onClick={() => setRegisteredPatient(null)}
                  className="rounded-md border border-emerald-300 bg-white px-3 py-1.5 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          {visitSuccess && (
            <div className="rounded-lg border border-teal-300 bg-teal-50 p-4 text-sm text-teal-950">
              <div className="font-bold">{visitSuccess.message}</div>
              {visitSuccess.reportCode && (
                <div className="mt-1 text-xs">
                  Report ID: <span className="font-mono font-bold">{visitSuccess.reportCode}</span>{" "}
                  · Total Charges: INR {(visitSuccess.totalAmount ?? 0).toFixed(2)}
                </div>
              )}
              <div className="mt-2.5 flex gap-2">
                <Link
                  to={`/patients?selected=${visitSuccess.patientId}`}
                  className="rounded-md bg-teal-700 px-3 py-1 text-xs font-semibold text-white hover:bg-teal-800"
                >
                  View Patient Record
                </Link>
              </div>
            </div>
          )}

          {duplicates.length > 0 && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
              <div className="font-bold">Possible Duplicate Patient Found</div>
              <p className="mt-0.5 text-xs text-amber-900">
                Select an existing patient below to record a new visit (including any selected tests
                below) without creating a duplicate patient ID.
              </p>
              <div className="mt-3 space-y-2">
                {duplicates.map((match) => (
                  <div
                    key={match.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-white px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-mono font-bold text-navy-900">
                        {match.patient_code}
                      </span>{" "}
                      <span className="font-semibold">{match.full_name}</span> · {match.phone} (
                      {match.match_reason})
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRecordExistingVisit(match)}
                      className="rounded-md bg-teal-600 px-3 py-1.5 font-semibold text-white hover:bg-teal-700"
                    >
                      Record Visit Instead
                    </button>
                  </div>
                ))}
              </div>
              <button
                type="button"
                onClick={() => void submitRegistration(true)}
                className="mt-3 text-xs font-semibold text-amber-900 underline hover:text-amber-700"
              >
                Register as a separate patient anyway
              </button>
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="space-y-6 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
          >
            {error && (
              <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
                {error}
              </div>
            )}

            {/* Section 1: Patient Information */}
            <div>
              <h2 className="border-b border-slate-200 pb-2 text-sm font-bold uppercase tracking-wide text-navy-900">
                1. Patient Information
              </h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Full Name <span className="text-red-600">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Aarav Sharma"
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Phone Number <span className="text-red-600">*</span>
                  </label>
                  <input
                    type="tel"
                    required
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="10-digit mobile number"
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Gender <span className="text-red-600">*</span>
                  </label>
                  <select
                    value={gender}
                    onChange={(e) => setGender(e.target.value as GenderType)}
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  >
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                  </select>
                </div>

                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-700">
                      DOB / Age <span className="text-red-600">*</span>
                    </span>
                    <div className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-[11px]">
                      <button
                        type="button"
                        onClick={() => setAgeMode("dob")}
                        className={`rounded px-2 py-0.5 font-medium ${
                          ageMode === "dob" ? "bg-white text-navy-900 shadow-sm" : "text-slate-600"
                        }`}
                      >
                        DOB
                      </button>
                      <button
                        type="button"
                        onClick={() => setAgeMode("age")}
                        className={`rounded px-2 py-0.5 font-medium ${
                          ageMode === "age" ? "bg-white text-navy-900 shadow-sm" : "text-slate-600"
                        }`}
                      >
                        Age
                      </button>
                    </div>
                  </div>
                  {ageMode === "dob" ? (
                    <input
                      type="date"
                      required
                      value={dateOfBirth}
                      onChange={(e) => setDateOfBirth(e.target.value)}
                      className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                    />
                  ) : (
                    <input
                      type="number"
                      required
                      min={0}
                      max={130}
                      value={ageYears}
                      onChange={(e) => setAgeYears(e.target.value)}
                      placeholder="Age in years"
                      className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                    />
                  )}
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Email (Optional)
                  </label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="patient@example.com"
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Address (Optional)
                  </label>
                  <input
                    type="text"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Street, area, city"
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>
              </div>
            </div>

            {/* Section 2: Referring Doctor & Visit Details */}
            <div>
              <h2 className="border-b border-slate-200 pb-2 text-sm font-bold uppercase tracking-wide text-navy-900">
                2. Referring Doctor &amp; Visit Details
              </h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Referring Doctor
                  </label>
                  <DoctorSelect
                    value={doctorId}
                    onChange={(id, doctor) => {
                      setDoctorId(id);
                      setSelectedDoctor(doctor);
                    }}
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Visit Type
                  </label>
                  <select
                    value={visitType}
                    onChange={(e) => setVisitType(e.target.value as VisitType)}
                    className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  >
                    <option value="Walk-in">Walk-in</option>
                    <option value="Follow-up">Follow-up</option>
                    <option value="Home Collection">Home Collection</option>
                    <option value="Doctor Referral">Doctor Referral</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Visit Notes (Optional)
                  </label>
                  <input
                    type="text"
                    value={visitNotes}
                    onChange={(e) => setVisitNotes(e.target.value)}
                    placeholder="e.g. Fasting sample, urgent"
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                  />
                </div>
              </div>
            </div>

            {/* Section 3: Select Laboratory Tests */}
            <div>
              <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                <h2 className="text-sm font-bold uppercase tracking-wide text-navy-900">
                  3. Select Laboratory Tests
                </h2>
                <Link
                  to="/tests"
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  Manage Catalogue
                </Link>
              </div>
              <div className="mt-4">
                <TestMultiSelect
                  selectedTests={selectedTests}
                  onChange={setSelectedTests}
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 border-t border-slate-200 pt-4">
              <button
                type="button"
                onClick={resetForm}
                className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear Form
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-md bg-teal-600 px-5 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
              >
                {submitting ? "Saving..." : "Register Patient & Start Visit"}
              </button>
            </div>
          </form>
        </div>

        {/* Right: Returning Patient Quick Lookup */}
        <div>
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-bold text-navy-900">Returning Patient Lookup</h3>
            <p className="mt-1 text-xs text-slate-600">
              Search an existing patient to book the selected doctor &amp; tests as a new visit
              without duplicating their patient record.
            </p>
            <div className="relative mt-3">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={lookupQuery}
                onChange={(e) => setLookupQuery(e.target.value)}
                placeholder="Search phone, name, or P-XXXX..."
                className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-teal-600 focus:outline-none"
              />
            </div>

            <div className="mt-4 space-y-2.5">
              {lookupLoading && (
                <div className="text-xs text-slate-500">Searching patients...</div>
              )}
              {!lookupLoading && lookupQuery.trim().length >= 2 && lookupResults.length === 0 && (
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                  No existing patient matched "{lookupQuery.trim()}".
                </div>
              )}
              {lookupResults.map((patient) => (
                <div
                  key={patient.id}
                  className="rounded-md border border-slate-200 p-3 text-sm hover:border-teal-400"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-mono font-bold text-navy-900">
                      {patient.patient_code}
                    </span>
                    <span className="text-slate-500">
                      {patient.visit_count} visit{patient.visit_count === 1 ? "" : "s"}
                    </span>
                  </div>
                  <div className="mt-1 font-semibold text-slate-900">{patient.full_name}</div>
                  <div className="text-xs text-slate-600">
                    {patient.phone} · {patient.display_age ?? "—"} yrs · {patient.gender}
                  </div>
                  <div className="mt-2.5 flex items-center gap-2">
                    <button
                      type="button"
                      disabled={submitting}
                      onClick={() => void handleRecordExistingVisit(patient)}
                      className="flex-1 rounded-md bg-navy-900 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-navy-800 disabled:opacity-60"
                    >
                      New Visit ({selectedTests.length} tests)
                    </button>
                    <Link
                      to={`/patients?selected=${patient.id}`}
                      className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      History
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </Layout>
  );
}
