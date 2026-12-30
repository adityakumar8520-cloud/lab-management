// Searchable Referring Doctor dropdown with Walk-in option and inline "+ Add New Doctor" modal.

import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ChevronDown, Plus, Search, X } from "lucide-react";
import { api } from "../api/client";
import type { Doctor } from "../types";

interface DoctorSelectProps {
  value: number | null; // null = Walk-in / Self-referred
  onChange: (doctorId: number | null, doctor: Doctor | null) => void;
}

export default function DoctorSelect({ value, onChange }: DoctorSelectProps) {
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);

  // Add Doctor modal state
  const [showModal, setShowModal] = useState(false);
  const [fullName, setFullName] = useState("");
  const [specialization, setSpecialization] = useState("");
  const [clinicName, setClinicName] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const loadDoctors = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listDoctors({ active_only: true });
      setDoctors(list);
    } catch {
      setDoctors([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDoctors();
  }, [loadDoctors]);

  useEffect(() => {
    const onOutsideClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutsideClick);
    return () => document.removeEventListener("mousedown", onOutsideClick);
  }, []);

  const selectedDoctor = useMemo(
    () => doctors.find((d) => d.id === value) ?? null,
    [doctors, value]
  );

  const filteredDoctors = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return doctors;
    return doctors.filter(
      (d) =>
        d.full_name.toLowerCase().includes(q) ||
        (d.specialization ?? "").toLowerCase().includes(q) ||
        (d.clinic_name ?? "").toLowerCase().includes(q) ||
        d.doctor_code.toLowerCase().includes(q)
    );
  }, [doctors, search]);

  const handleSaveDoctor = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setModalError(null);
    try {
      const created = await api.createDoctor({
        full_name: fullName.trim(),
        specialization: specialization.trim() || null,
        clinic_name: clinicName.trim() || null,
        phone: phone.trim() || null,
        address: address.trim() || null,
      });
      await loadDoctors();
      onChange(created.id, created);
      setShowModal(false);
      setOpen(false);
      setFullName("");
      setSpecialization("");
      setClinicName("");
      setPhone("");
      setAddress("");
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Could not save doctor.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between rounded-md border border-slate-300 bg-white px-3 py-2 text-left text-sm text-slate-900 hover:border-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
      >
        <span className="truncate">
          {selectedDoctor ? (
            <span>
              <span className="font-semibold text-navy-900">{selectedDoctor.full_name}</span>
              {selectedDoctor.specialization && (
                <span className="text-slate-600"> · {selectedDoctor.specialization}</span>
              )}
              {selectedDoctor.clinic_name && (
                <span className="text-slate-500"> ({selectedDoctor.clinic_name})</span>
              )}
            </span>
          ) : (
            <span className="font-medium text-slate-800">Walk-in / Self-referred</span>
          )}
        </span>
        <ChevronDown className="ml-2 h-4 w-4 shrink-0 text-slate-500" />
      </button>

      {open && (
        <div className="absolute z-40 mt-1 w-full rounded-lg border border-slate-300 bg-white shadow-lg">
          <div className="border-b border-slate-200 p-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                autoFocus
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search doctor by name or specialization..."
                className="w-full rounded-md border border-slate-300 py-1.5 pl-8 pr-3 text-sm focus:border-teal-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="max-h-60 overflow-y-auto py-1">
            <button
              type="button"
              onClick={() => {
                onChange(null, null);
                setOpen(false);
              }}
              className={`flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-slate-100 ${
                value === null ? "bg-teal-50 font-semibold text-teal-900" : "text-slate-800"
              }`}
            >
              <span>Walk-in / Self-referred</span>
              <span className="text-xs text-slate-500">No referring doctor</span>
            </button>

            <div className="my-1 border-t border-slate-100" />

            {loading ? (
              <div className="px-3 py-3 text-xs text-slate-500">Loading doctors...</div>
            ) : filteredDoctors.length === 0 ? (
              <div className="px-3 py-3 text-xs text-slate-500">
                No active doctors matched "{search.trim()}".
              </div>
            ) : (
              filteredDoctors.map((doc) => (
                <button
                  key={doc.id}
                  type="button"
                  onClick={() => {
                    onChange(doc.id, doc);
                    setOpen(false);
                  }}
                  className={`block w-full px-3 py-2 text-left text-sm hover:bg-slate-100 ${
                    value === doc.id ? "bg-teal-50" : ""
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-navy-900">{doc.full_name}</span>
                    <span className="font-mono text-[11px] text-slate-500">
                      {doc.doctor_code}
                    </span>
                  </div>
                  <div className="text-xs text-slate-600">
                    {doc.specialization || "General Practice"}
                    {doc.clinic_name ? ` · ${doc.clinic_name}` : ""}
                  </div>
                </button>
              ))
            )}
          </div>

          <div className="border-t border-slate-200 bg-slate-50 p-2">
            <button
              type="button"
              onClick={() => {
                setModalError(null);
                setShowModal(true);
              }}
              className="flex w-full items-center justify-center gap-1.5 rounded-md border border-teal-600 bg-white px-3 py-1.5 text-xs font-semibold text-teal-700 hover:bg-teal-50"
            >
              <Plus className="h-3.5 w-3.5" />
              Add New Doctor
            </button>
          </div>
        </div>
      )}

      {/* Inline Add New Doctor Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h3 className="text-base font-bold text-navy-900">Add Referring Doctor</h3>
                <p className="text-xs text-slate-600">
                  Doctor ID is generated automatically and selected on save.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="rounded-md p-1 text-slate-500 hover:bg-slate-100"
                aria-label="Close add doctor modal"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={(e) => void handleSaveDoctor(e)} className="space-y-3 p-5">
              {modalError && (
                <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {modalError}
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Full Name <span className="text-red-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  autoFocus
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Dr. Rajesh Kulkarni"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Specialization
                </label>
                <input
                  type="text"
                  value={specialization}
                  onChange={(e) => setSpecialization(e.target.value)}
                  placeholder="e.g. General Physician, Gynaecology"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Clinic / Hospital Name
                </label>
                <input
                  type="text"
                  value={clinicName}
                  onChange={(e) => setClinicName(e.target.value)}
                  placeholder="e.g. City Care Hospital"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Contact Number
                </label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="e.g. 9822011223"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Address (Optional)
                </label>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Clinic address"
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
                />
              </div>

              <div className="flex justify-end gap-2 border-t border-slate-200 pt-3">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
                >
                  {saving ? "Saving..." : "Save Doctor"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
