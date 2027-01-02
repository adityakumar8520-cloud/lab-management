// Phase 4: Direct Image-to-Result Auto-Seed (Laptop or Phone QR) + AI Double-Check Verification

import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  CheckCircle2,
  Copy,
  Laptop,
  Loader2,
  QrCode,
  ShieldAlert,
  Smartphone,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { PhoneUploadSession, ReportSourceUpload } from "../types";

interface Props {
  orderId: number;
  canEdit: boolean;
  onResultsAutoSeeded?: () => void;
  onApplyExtracted?: (
    items: Array<{
      parameter_id: number;
      value_numeric?: number | null;
      value_text?: string | null;
    }>
  ) => void;
}

const STATUS_BADGE: Record<string, string> = {
  verified: "bg-emerald-100 text-emerald-800",
  extracted: "bg-sky-100 text-sky-800",
  mismatch: "bg-red-100 text-red-800",
  manual_review_required: "bg-amber-100 text-amber-800",
  pending: "bg-slate-100 text-slate-700",
};

export default function ResultImageUploadPanel({
  orderId,
  canEdit,
  onResultsAutoSeeded,
  onApplyExtracted,
}: Props) {
  const [uploads, setUploads] = useState<ReportSourceUpload[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [showChooser, setShowChooser] = useState(false);
  const [phoneSession, setPhoneSession] = useState<PhoneUploadSession | null>(null);
  const [creatingQr, setCreatingQr] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadUploads = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listOrderUploads(orderId);
      setUploads(list);
    } catch {
      // Ignore quietly if order just changed
    } finally {
      setLoading(false);
    }
  }, [orderId]);

  useEffect(() => {
    setPhoneSession(null);
    setShowChooser(false);
    void loadUploads();
  }, [loadUploads]);

  // Auto-poll phone QR upload session until technician snaps & uploads from phone
  useEffect(() => {
    if (!phoneSession || phoneSession.status !== "pending") return;
    const timer = window.setInterval(async () => {
      try {
        const res = await api.getPhoneUploadSessionStatus(orderId, phoneSession.token);
        if (res.status === "uploaded") {
          setPhoneSession((prev) => (prev ? { ...prev, status: "uploaded" } : null));
          setNotice("Photo received from phone! Refreshing results & verification status...");
          await loadUploads();
          onResultsAutoSeeded?.();
        } else if (res.status === "expired") {
          setPhoneSession((prev) => (prev ? { ...prev, status: "expired" } : null));
        }
      } catch {
        // Keep polling gently
      }
    }, 2500);
    return () => window.clearInterval(timer);
  }, [phoneSession, orderId, loadUploads, onResultsAutoSeeded]);

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setShowChooser(false);
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.uploadOrderSourceImage(orderId, file);
      setUploads((prev) => [created, ...prev]);
      const seeded = created.auto_seeded_count ?? 0;
      if (seeded > 0) {
        setNotice(
          `Auto-seeded ${seeded} parameter(s) into the report and ran AI double-check (${created.extraction_status}).`
        );
        onResultsAutoSeeded?.();
      } else {
        setNotice(
          created.notes ||
            `Uploaded '${created.filename}' successfully.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleStartPhoneQr = async () => {
    setShowChooser(false);
    setCreatingQr(true);
    setError(null);
    setNotice(null);
    setCopied(false);
    try {
      const session = await api.createPhoneUploadSession(orderId);
      setPhoneSession(session);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate phone upload QR code."
      );
    } finally {
      setCreatingQr(false);
    }
  };

  const handleCopyLink = async () => {
    if (!phoneSession) return;
    try {
      await navigator.clipboard.writeText(phoneSession.upload_url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard failures
    }
  };

  const handleVerify = async (uploadId: number) => {
    setVerifyingId(uploadId);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.verifyOrderUpload(orderId, uploadId);
      setUploads((prev) => prev.map((u) => (u.id === uploadId ? updated : u)));
      setNotice(updated.notes || `Verification complete: ${updated.extraction_status}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setVerifyingId(null);
    }
  };

  const handleConfirmManual = async (uploadId: number) => {
    setVerifyingId(uploadId);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.confirmManualOrderUpload(
        orderId,
        uploadId,
        "Double-checked manually side-by-side against uploaded source image."
      );
      setUploads((prev) => prev.map((u) => (u.id === uploadId ? updated : u)));
      setNotice("Manual double-check verification recorded.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record verification.");
    } finally {
      setVerifyingId(null);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-sm font-bold text-navy-900">
            <Sparkles className="h-4 w-4 text-teal-600" />
            Auto-Seed Results from Photo &amp; AI Double-Check
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Upload an analyzer printout/worksheet (from Laptop or Phone QR). Extracted values auto-seed into the PDF report (the photo itself is never printed inside the PDF), then AI double-checks every value against the photo.
          </p>
        </div>

        {canEdit && (
          <button
            type="button"
            disabled={uploading || creatingQr}
            onClick={() => setShowChooser((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-teal-800 disabled:opacity-50"
          >
            {uploading || creatingQr ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                {uploading ? "Reading & Seeding..." : "Generating QR..."}
              </>
            ) : (
              <>
                <Upload className="h-3.5 w-3.5" />
                Upload Result Photo
              </>
            )}
          </button>
        )}
      </div>

      {/* Choice Prompt: With Laptop or With Phone (QR / Link) */}
      {showChooser && canEdit && (
        <div className="mt-3 rounded-xl border border-teal-200 bg-teal-50/60 p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-bold text-teal-900">
              How do you want to upload the result photo?
            </span>
            <button
              type="button"
              onClick={() => setShowChooser(false)}
              className="text-slate-500 hover:text-slate-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 text-left transition hover:border-teal-500 hover:shadow-sm">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                <Laptop className="h-4 w-4" />
              </div>
              <div>
                <div className="text-xs font-bold text-slate-900">With Laptop</div>
                <div className="text-[11px] text-slate-500">
                  Pick PNG / JPEG / WebP file from this computer
                </div>
              </div>
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={uploading}
                onChange={(e) => void handleFileChange(e)}
                className="hidden"
              />
            </label>

            <button
              type="button"
              onClick={() => void handleStartPhoneQr()}
              className="flex items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 text-left transition hover:border-teal-500 hover:shadow-sm"
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-100 text-teal-700">
                <Smartphone className="h-4 w-4" />
              </div>
              <div>
                <div className="text-xs font-bold text-slate-900">
                  With Phone (QR / Link)
                </div>
                <div className="text-[11px] text-slate-500">
                  Generate a scannable QR code &amp; link to snap on mobile
                </div>
              </div>
            </button>
          </div>
        </div>
      )}

      {/* Active Phone Upload QR Code Card */}
      {phoneSession && (
        <div className="mt-3 rounded-xl border border-sky-200 bg-sky-50/70 p-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4">
              <div className="rounded-lg border border-slate-200 bg-white p-2 shadow-sm">
                <img
                  src={phoneSession.qr_svg_data_url}
                  alt="Phone upload QR code"
                  className="h-32 w-32"
                />
              </div>
              <div className="space-y-1.5 text-xs">
                <div className="flex items-center gap-1.5 font-bold text-navy-900">
                  <QrCode className="h-4 w-4 text-teal-700" />
                  Scan with your Phone Camera to Upload
                </div>
                <p className="max-w-xs text-slate-600">
                  Link expires in 30 minutes. Once you upload from your phone, results will auto-seed here automatically.
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <a
                    href={phoneSession.upload_url}
                    target="_blank"
                    rel="noreferrer"
                    className="max-w-xs truncate rounded border border-slate-300 bg-white px-2.5 py-1 font-mono text-[11px] text-sky-700 hover:underline"
                  >
                    {phoneSession.upload_url}
                  </a>
                  <button
                    type="button"
                    onClick={() => void handleCopyLink()}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Copy className="h-3 w-3" />
                    {copied ? "Copied!" : "Copy"}
                  </button>
                </div>
                <div className="pt-1">
                  {phoneSession.status === "pending" && (
                    <span className="inline-flex items-center gap-1.5 font-semibold text-sky-700">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Waiting for phone upload...
                    </span>
                  )}
                  {phoneSession.status === "uploaded" && (
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Uploaded from phone! Results refreshed.
                    </span>
                  )}
                  {phoneSession.status === "expired" && (
                    <span className="font-semibold text-amber-700">
                      Link expired. Click Upload Result Photo → With Phone to generate a new QR.
                    </span>
                  )}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setPhoneSession(null)}
              className="text-slate-400 hover:text-slate-600"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-800">
          {notice}
        </div>
      )}

      {loading ? (
        <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          Loading uploaded source images...
        </div>
      ) : uploads.length === 0 ? (
        <p className="mt-3 text-xs text-slate-500">
          No source image uploaded for this order yet.
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          {uploads.map((u) => (
            <div
              key={u.id}
              className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-[160px_1fr]"
            >
              <a
                href={u.image_data_url}
                target="_blank"
                rel="noreferrer"
                className="block overflow-hidden rounded-lg border border-slate-200 bg-white"
              >
                <img
                  src={u.image_data_url}
                  alt={u.filename}
                  className="h-32 w-full object-contain"
                />
              </a>

              <div className="space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold text-slate-900">{u.filename}</span>{" "}
                    <span className="text-slate-500">
                      ({Math.round(u.file_size_bytes / 1024)} KB)
                    </span>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                      STATUS_BADGE[u.extraction_status] || STATUS_BADGE.pending
                    }`}
                  >
                    {u.extraction_status.replace(/_/g, " ")}
                  </span>
                </div>

                <div className="text-slate-600">
                  Mode:{" "}
                  <span className="font-medium text-slate-800">
                    {u.verification_mode === "gemini_vision"
                      ? "AI Vision (Gemini) — Auto-Seed & Double-Check"
                      : "Manual Side-by-Side Review (configure GEMINI_API_KEY to enable auto-seed AI OCR)"}
                  </span>
                </div>

                {u.notes && <p className="text-slate-700">{u.notes}</p>}

                {u.verified_by_name && (
                  <div className="inline-flex items-center gap-1 text-emerald-700">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Verified by {u.verified_by_name}
                  </div>
                )}

                {u.verification?.mismatches_count ? (
                  <div className="inline-flex items-center gap-1 rounded bg-red-100 px-2 py-1 font-semibold text-red-700">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    {u.verification.mismatches_count} mismatch(es) detected — please review!
                  </div>
                ) : null}

                {u.verification?.checks && u.verification.checks.length > 0 && (
                  <div className="max-h-36 overflow-y-auto rounded border border-slate-200 bg-white">
                    <table className="min-w-full divide-y divide-slate-100 text-[11px]">
                      <thead className="bg-slate-100 text-left font-semibold text-slate-600">
                        <tr>
                          <th className="px-2 py-1">Param</th>
                          <th className="px-2 py-1">Seeded</th>
                          <th className="px-2 py-1">Image</th>
                          <th className="px-2 py-1">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {u.verification.checks.map((c, idx) => (
                          <tr key={`${c.parameter_code ?? idx}-${idx}`}>
                            <td className="px-2 py-1 font-medium text-slate-800">
                              {c.parameter_name || c.parameter_code || "—"}
                            </td>
                            <td className="px-2 py-1">{c.entered_value || "—"}</td>
                            <td className="px-2 py-1">{c.image_value ?? "—"}</td>
                            <td className="px-2 py-1 uppercase">{c.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {canEdit && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {u.extracted.length > 0 && onApplyExtracted && (
                      <button
                        type="button"
                        onClick={() => onApplyExtracted(u.extracted)}
                        className="rounded border border-sky-600 bg-white px-2.5 py-1 font-semibold text-sky-700 hover:bg-sky-50"
                      >
                        Re-apply {u.extracted.length} Extracted Value(s)
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={verifyingId === u.id}
                      onClick={() => void handleVerify(u.id)}
                      className="inline-flex items-center gap-1 rounded border border-teal-600 bg-white px-2.5 py-1 font-semibold text-teal-700 hover:bg-teal-50 disabled:opacity-50"
                    >
                      <Sparkles className="h-3 w-3" />
                      {verifyingId === u.id ? "Checking..." : "Re-run AI Double-Check"}
                    </button>
                    <button
                      type="button"
                      disabled={verifyingId === u.id}
                      onClick={() => void handleConfirmManual(u.id)}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      Confirm Manual Check
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
