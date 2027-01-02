// Laboratory branding settings, database backups, and audit log viewer.

import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type { AuditLogItem, BackupFileItem, LabSetting } from "../types";

type TabId = "branding" | "backups" | "audit";

export default function Settings() {
  const { user } = useAuth();
  const isAdmin = user?.role === "administrator";
  const canViewAudit = user?.role === "administrator" || user?.role === "approver";

  const [tab, setTab] = useState<TabId>("branding");
  const [settings, setSettings] = useState<LabSetting | null>(null);
  const [backups, setBackups] = useState<BackupFileItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const labData = await api.getLabSettings();
      setSettings(labData);
      if (isAdmin) {
        const backupList = await api.listBackups();
        setBackups(backupList);
      }
      if (canViewAudit) {
        const logs = await api.listAuditLogs(60);
        setAuditLogs(logs);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load settings.");
    } finally {
      setLoading(false);
    }
  }, [isAdmin, canViewAudit]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleImageFile = (
    event: ChangeEvent<HTMLInputElement>,
    field: "logo_data_url" | "default_signatory_signature_data_url"
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > 1_500_000) {
      setError("Image file must be smaller than 1.5 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setSettings((prev) =>
          prev ? { ...prev, [field]: reader.result as string } : null
        );
      }
    };
    reader.readAsDataURL(file);
  };

  const handleClearBranding = () => {
    if (!settings) return;
    setSettings({
      ...settings,
      lab_name: "",
      tagline: null,
      address: null,
      city: null,
      state: null,
      pin_code: null,
      phone: null,
      email: null,
      website: null,
      registration_number: null,
      accreditation_info: null,
      logo_data_url: null,
      report_header_note: null,
      report_footer_note: null,
      report_disclaimer: null,
      default_signatory_name: null,
      default_signatory_qualification: null,
      default_signatory_designation: null,
      default_signatory_reg_no: null,
      default_signatory_signature_data_url: null,
    });
  };

  const handlePreviewReport = async () => {
    setError(null);
    try {
      await api.previewBrandingReportPdf();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview PDF.");
    }
  };

  const handleSaveSettings = async (event: FormEvent) => {
    event.preventDefault();
    if (!settings || !isAdmin) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateLabSettings({
        lab_name: settings.lab_name,
        tagline: settings.tagline,
        address: settings.address,
        city: settings.city,
        state: settings.state,
        pin_code: settings.pin_code,
        phone: settings.phone,
        email: settings.email,
        website: settings.website,
        registration_number: settings.registration_number,
        accreditation_info: settings.accreditation_info,
        logo_data_url: settings.logo_data_url,
        report_header_note: settings.report_header_note,
        report_footer_note: settings.report_footer_note,
        report_disclaimer: settings.report_disclaimer,
        default_signatory_name: settings.default_signatory_name,
        default_signatory_qualification: settings.default_signatory_qualification,
        default_signatory_designation: settings.default_signatory_designation,
        default_signatory_reg_no: settings.default_signatory_reg_no,
        default_signatory_signature_data_url:
          settings.default_signatory_signature_data_url,
        show_patient_phone_on_report: settings.show_patient_phone_on_report,
        report_accent_color: settings.report_accent_color ?? "#0f766e",
        report_header_style: settings.report_header_style ?? "classic",
        letterhead_top_margin_mm: settings.letterhead_top_margin_mm ?? 14,
        show_qr_code_on_report: settings.show_qr_code_on_report ?? true,
        show_specimen_on_report: settings.show_specimen_on_report ?? true,
        public_base_url: settings.public_base_url ?? null,
      });
      setSettings(updated);
      setMessage("Laboratory profile, branding, and authorized signatory saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleBackupNow = async () => {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const res = await api.createBackup();
      setMessage(res.message);
      const backupList = await api.listBackups();
      setBackups(backupList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backup failed.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Layout
      title="Settings"
      subtitle="Configure laboratory branding, report headers/footers, database backups, and audit logs."
    >
      <div className="mb-6 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        <button
          type="button"
          onClick={() => setTab("branding")}
          className={`rounded-lg px-4 py-2 text-sm font-semibold ${
            tab === "branding"
              ? "bg-navy-900 text-white"
              : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
          }`}
        >
          Laboratory Branding &amp; Reports
        </button>
        {isAdmin && (
          <button
            type="button"
            onClick={() => setTab("backups")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold ${
              tab === "backups"
                ? "bg-navy-900 text-white"
                : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            Database Backups
          </button>
        )}
        {canViewAudit && (
          <button
            type="button"
            onClick={() => setTab("audit")}
            className={`rounded-lg px-4 py-2 text-sm font-semibold ${
              tab === "audit"
                ? "bg-navy-900 text-white"
                : "bg-white text-slate-700 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            Audit Logs
          </button>
        )}
      </div>

      {message && (
        <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          Loading configuration...
        </div>
      ) : tab === "branding" && settings ? (
        <form
          onSubmit={(e) => void handleSaveSettings(e)}
          className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          {!isAdmin && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
              Read-only view. Only Administrators can modify laboratory settings.
            </div>
          )}

          <div className="border-b border-slate-200 pb-2">
            <h2 className="text-base font-bold text-navy-900">
              Laboratory Profile &amp; Report Branding
            </h2>
            <p className="text-xs text-slate-500">
              Leave fields blank to generate a clean letterhead without placeholder names or fake contact details.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Laboratory / Diagnostic Center Name
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.lab_name}
                onChange={(e) => setSettings({ ...settings, lab_name: e.target.value })}
                placeholder="Enter your laboratory name"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Tagline / Subtitle
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.tagline ?? ""}
                onChange={(e) => setSettings({ ...settings, tagline: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Contact Number
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.phone ?? ""}
                onChange={(e) => setSettings({ ...settings, phone: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Email Address
              </label>
              <input
                type="email"
                disabled={!isAdmin}
                value={settings.email ?? ""}
                onChange={(e) => setSettings({ ...settings, email: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Website (optional)
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.website ?? ""}
                onChange={(e) => setSettings({ ...settings, website: e.target.value })}
                placeholder="https://"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Street Address
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.address ?? ""}
                onChange={(e) => setSettings({ ...settings, address: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div className="grid grid-cols-3 gap-3 sm:col-span-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  City
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.city ?? ""}
                  onChange={(e) => setSettings({ ...settings, city: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  State
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.state ?? ""}
                  onChange={(e) => setSettings({ ...settings, state: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  PIN Code
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.pin_code ?? ""}
                  onChange={(e) => setSettings({ ...settings, pin_code: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Laboratory Registration Number (optional)
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.registration_number ?? ""}
                onChange={(e) =>
                  setSettings({ ...settings, registration_number: e.target.value })
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Accreditation Details (optional)
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.accreditation_info ?? ""}
                onChange={(e) =>
                  setSettings({ ...settings, accreditation_info: e.target.value })
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Report Header Text
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.report_header_note ?? ""}
                onChange={(e) =>
                  setSettings({ ...settings, report_header_note: e.target.value })
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Report Footer Text
              </label>
              <input
                type="text"
                disabled={!isAdmin}
                value={settings.report_footer_note ?? ""}
                onChange={(e) =>
                  setSettings({ ...settings, report_footer_note: e.target.value })
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Report Disclaimer
              </label>
              <textarea
                rows={2}
                disabled={!isAdmin}
                value={settings.report_disclaimer ?? ""}
                onChange={(e) =>
                  setSettings({ ...settings, report_disclaimer: e.target.value })
                }
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Upload Laboratory Logo (PNG, JPEG, WebP, SVG)
              </label>
              <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                {settings.logo_data_url ? (
                  <img
                    src={settings.logo_data_url}
                    alt="Lab Logo"
                    className="h-14 w-auto rounded bg-white p-1 shadow-sm"
                  />
                ) : (
                  <div className="text-xs text-slate-500">No logo uploaded yet</div>
                )}
                {isAdmin && (
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp,image/svg+xml"
                      onChange={(e) => handleImageFile(e, "logo_data_url")}
                      className="text-xs text-slate-600"
                    />
                    {settings.logo_data_url && (
                      <button
                        type="button"
                        onClick={() => setSettings({ ...settings, logo_data_url: null })}
                        className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100"
                      >
                        Remove Logo
                      </button>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Phase 4: Report Layout & QR Online Viewing Customization */}
          <div className="border-t border-slate-200 pt-5">
            <h2 className="text-base font-bold text-navy-900">
              Report Customization &amp; Online QR Code
            </h2>
            <p className="mb-4 text-xs text-slate-500">
              Customize report appearance, pre-printed letterhead spacing, and unique per-patient QR verification links.
            </p>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Header Layout Style
                </label>
                <select
                  disabled={!isAdmin}
                  value={settings.report_header_style ?? "classic"}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      report_header_style: e.target.value as
                        | "classic"
                        | "centered"
                        | "minimal"
                        | "preprinted",
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                >
                  <option value="classic">Classic (Logo Left + Details)</option>
                  <option value="centered">Centered Letterhead</option>
                  <option value="minimal">Minimal (Compact Name &amp; Address)</option>
                  <option value="preprinted">Pre-Printed Stationery (Blank Header)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Brand Accent Color
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="color"
                    disabled={!isAdmin}
                    value={settings.report_accent_color ?? "#0f766e"}
                    onChange={(e) =>
                      setSettings({ ...settings, report_accent_color: e.target.value })
                    }
                    className="h-9 w-12 cursor-pointer rounded border border-slate-300 p-0.5 disabled:opacity-50"
                  />
                  <input
                    type="text"
                    disabled={!isAdmin}
                    value={settings.report_accent_color ?? "#0f766e"}
                    onChange={(e) =>
                      setSettings({ ...settings, report_accent_color: e.target.value })
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm disabled:bg-slate-50"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Top Margin (mm)
                </label>
                <input
                  type="number"
                  min={8}
                  max={60}
                  step={1}
                  disabled={!isAdmin}
                  value={settings.letterhead_top_margin_mm ?? 14}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      letterhead_top_margin_mm: Number(e.target.value) || 14,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div className="sm:col-span-2 lg:col-span-3">
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Public Base URL (for QR Code Online Report Links)
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.public_base_url ?? ""}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      public_base_url: e.target.value || null,
                    })
                  }
                  placeholder="e.g. https://reports.yourlab.com (leave blank for local http://127.0.0.1:5173)"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-6 text-xs text-slate-700">
              <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  disabled={!isAdmin}
                  checked={settings.show_qr_code_on_report ?? true}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      show_qr_code_on_report: e.target.checked,
                    })
                  }
                />
                Show unique QR code on PDF reports
              </label>
              <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  disabled={!isAdmin}
                  checked={settings.show_specimen_on_report ?? true}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      show_specimen_on_report: e.target.checked,
                    })
                  }
                />
                Show Sample ID &amp; collection date on report
              </label>
            </div>
          </div>

          {/* Authorized Signatory / Variable Lab Director Section */}
          <div className="border-t border-slate-200 pt-5">
            <h2 className="text-base font-bold text-navy-900">
              Authorized Signatory (Lab Director)
            </h2>
            <p className="mb-4 text-xs text-slate-500">
              Leave blank to omit the signatory name and signature area on generated PDF reports.
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Lab Director Name
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.default_signatory_name ?? ""}
                  onChange={(e) =>
                    setSettings({ ...settings, default_signatory_name: e.target.value })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Qualification
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.default_signatory_qualification ?? ""}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      default_signatory_qualification: e.target.value,
                    })
                  }
                  placeholder="e.g. MD (Pathology)"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Designation
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.default_signatory_designation ?? ""}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      default_signatory_designation: e.target.value,
                    })
                  }
                  placeholder="Lab Director"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Registration Number (optional)
                </label>
                <input
                  type="text"
                  disabled={!isAdmin}
                  value={settings.default_signatory_reg_no ?? ""}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      default_signatory_reg_no: e.target.value,
                    })
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Upload Signature (optional — PNG, JPEG, WebP)
                </label>
                <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                  {settings.default_signatory_signature_data_url ? (
                    <img
                      src={settings.default_signatory_signature_data_url}
                      alt="Director Signature"
                      className="h-12 w-auto rounded bg-white p-1 shadow-sm"
                    />
                  ) : (
                    <div className="text-xs text-slate-500">No signature uploaded</div>
                  )}
                  {isAdmin && (
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        onChange={(e) =>
                          handleImageFile(e, "default_signatory_signature_data_url")
                        }
                        className="text-xs text-slate-600"
                      />
                      {settings.default_signatory_signature_data_url && (
                        <button
                          type="button"
                          onClick={() =>
                            setSettings({
                              ...settings,
                              default_signatory_signature_data_url: null,
                            })
                          }
                          className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-100"
                        >
                          Remove Signature
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="border-t border-slate-200 pt-4">
            <label className="inline-flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={settings.show_patient_phone_on_report}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    show_patient_phone_on_report: e.target.checked,
                  })
                }
                className="h-4 w-4 rounded border-slate-300 text-teal-600"
              />
              <span>Display patient phone number on printed PDF reports (privacy setting)</span>
            </label>
          </div>

          {isAdmin && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-4">
              <button
                type="button"
                onClick={handleClearBranding}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Clear Branding Fields
              </button>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => void handlePreviewReport()}
                  className="rounded-lg border border-teal-600 bg-white px-4 py-2 text-sm font-semibold text-teal-700 hover:bg-teal-50"
                >
                  Preview Report
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg bg-teal-600 px-5 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-60"
                >
                  {saving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </div>
          )}
        </form>
      ) : tab === "backups" && isAdmin ? (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-bold text-navy-900">SQLite Database Backups</h2>
              <p className="text-xs text-slate-600">
                Automatic backups run before schema migrations. You can also create a snapshot anytime.
              </p>
            </div>
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleBackupNow()}
              className="rounded-lg bg-navy-900 px-4 py-2 text-sm font-semibold text-white hover:bg-navy-800 disabled:opacity-60"
            >
              {saving ? "Backing up..." : "Create Backup Now"}
            </button>
          </div>

          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-2.5">Backup File</th>
                  <th className="px-4 py-2.5">Size</th>
                  <th className="px-4 py-2.5">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {backups.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-6 text-center text-slate-500">
                      No backup files yet.
                    </td>
                  </tr>
                ) : (
                  backups.map((b) => (
                    <tr key={b.filename}>
                      <td className="px-4 py-2.5 font-mono text-xs font-medium text-navy-900">
                        {b.filename}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {(b.size_bytes / 1024).toFixed(1)} KB
                      </td>
                      <td className="px-4 py-2.5 text-xs text-slate-500">
                        {new Date(b.created_at).toLocaleString("en-IN")}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Staff</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {auditLogs.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                    No audit log entries recorded yet.
                  </td>
                </tr>
              ) : (
                auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="whitespace-nowrap px-4 py-2.5 text-xs text-slate-500">
                      {new Date(log.created_at).toLocaleString("en-IN")}
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-slate-900">{log.staff_name}</div>
                      <div className="text-xs uppercase text-slate-500">{log.staff_role}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-navy-900">{log.action}</td>
                    <td className="px-4 py-2.5 text-slate-700">{log.summary}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </Layout>
  );
}
