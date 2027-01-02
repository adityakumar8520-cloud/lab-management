// Phase 4: Direct Image-to-Result Upload (Phone Camera & Laptop) + AI Double-Check Verification

import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  Camera,
  CheckCircle2,
  Loader2,
  ShieldAlert,
  Sparkles,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import type { ReportSourceUpload } from "../types";

interface Props {
  orderId: number;
  canEdit: boolean;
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
  onApplyExtracted,
}: Props) {
  const [uploads, setUploads] = useState<ReportSourceUpload[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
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
    void loadUploads();
  }, [loadUploads]);

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const created = await api.uploadOrderSourceImage(orderId, file);
      setUploads((prev) => [created, ...prev]);
      setNotice(
        created.notes ||
          `Uploaded '${created.filename}' successfully.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image upload failed.");
    } finally {
      setUploading(false);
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
            Direct Result Upload from Image &amp; AI Double-Check
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Upload an analyzer printout or lab worksheet from your laptop or phone camera, review values, and double-check before approving the PDF.
          </p>
        </div>

        {canEdit && (
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-teal-600 bg-teal-50 px-3 py-1.5 text-xs font-semibold text-teal-700 hover:bg-teal-100">
              <Camera className="h-3.5 w-3.5" />
              {uploading ? "Uploading..." : "Take Photo (Phone)"}
              <input
                type="file"
                accept="image/*"
                capture="environment"
                disabled={uploading}
                onChange={(e) => void handleFileChange(e)}
                className="hidden"
              />
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800">
              <Upload className="h-3.5 w-3.5" />
              {uploading ? "Uploading..." : "Upload Image"}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={uploading}
                onChange={(e) => void handleFileChange(e)}
                className="hidden"
              />
            </label>
          </div>
        )}
      </div>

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
                      ? "AI Vision (Gemini)"
                      : "Manual Side-by-Side Review (configure GEMINI_API_KEY for auto AI OCR)"}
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
                          <th className="px-2 py-1">Entered</th>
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
                        Apply {u.extracted.length} Extracted Value(s)
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={verifyingId === u.id}
                      onClick={() => void handleVerify(u.id)}
                      className="inline-flex items-center gap-1 rounded border border-teal-600 bg-white px-2.5 py-1 font-semibold text-teal-700 hover:bg-teal-50 disabled:opacity-50"
                    >
                      <Sparkles className="h-3 w-3" />
                      {verifyingId === u.id ? "Checking..." : "AI Double-Check"}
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
