// Mobile-friendly public page reached by scanning the "Upload with Phone" QR code on laptop.

import { useEffect, useState, type ChangeEvent } from "react";
import { useParams } from "react-router-dom";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Image as ImageIcon,
  Loader2,
} from "lucide-react";
import { api } from "../api/client";
import type { PublicPhoneUploadInfo } from "../types";

export default function PhoneUpload() {
  const { token = "" } = useParams<{ token: string }>();
  const [info, setInfo] = useState<PublicPhoneUploadInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<{
    auto_seeded_count: number;
    extraction_status: string;
    message: string;
  } | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getPublicPhoneUploadInfo(token)
      .then(setInfo)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load upload session.")
      )
      .finally(() => setLoading(false));
  }, [token]);

  const handleFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const res = await api.submitPublicPhoneUpload(token, file);
      setDone({
        auto_seeded_count: res.auto_seeded_count,
        extraction_status: res.extraction_status,
        message: res.message,
      });
      setInfo((prev) => (prev ? { ...prev, status: "uploaded" } : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading upload session...
        </div>
      </div>
    );
  }

  if (!info) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="w-full max-w-sm rounded-2xl border border-red-200 bg-white p-6 text-center shadow-sm">
          <AlertTriangle className="mx-auto h-8 w-8 text-red-600" />
          <h1 className="mt-3 text-base font-bold text-slate-900">Link Unavailable</h1>
          <p className="mt-1 text-xs text-slate-600">{error || "Invalid upload link."}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 px-4 py-8">
      <div className="mx-auto max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-teal-50 text-teal-700">
            <Camera className="h-6 w-6" />
          </div>
          <h1 className="mt-3 text-lg font-bold text-slate-900">
            Upload Result Photo
          </h1>
          <p className="mt-1 text-xs text-slate-500">
            Snap the analyzer printout or worksheet. Results will auto-seed into the report on your laptop.
          </p>
        </div>

        <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs space-y-1">
          <div>
            <span className="font-semibold text-slate-500">Order: </span>
            <span className="font-mono font-bold text-slate-900">{info.order_code}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-500">Patient: </span>
            <span className="font-semibold text-slate-900">{info.patient_name}</span>
          </div>
          <div>
            <span className="font-semibold text-slate-500">Tests: </span>
            <span className="text-slate-700">{info.tests.join(", ") || "—"}</span>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {done ? (
          <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-center">
            <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-600" />
            <h2 className="mt-2 text-sm font-bold text-emerald-900">
              Photo Uploaded!
            </h2>
            <p className="mt-1 text-xs text-emerald-800">
              {done.auto_seeded_count > 0
                ? `${done.auto_seeded_count} parameter(s) auto-seeded & double-checked.`
                : done.message}
            </p>
            <p className="mt-2 text-[11px] text-emerald-700">
              You can now return to your laptop screen — it refreshes automatically.
            </p>
          </div>
        ) : info.status === "expired" ? (
          <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-center text-xs text-amber-800">
            This upload link has expired. Generate a fresh QR code on your laptop.
          </div>
        ) : info.status === "uploaded" ? (
          <div className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-center text-xs text-emerald-800">
            A photo has already been uploaded for this session.
          </div>
        ) : (
          <div className="mt-6 space-y-3">
            <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-teal-700 px-4 py-3.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-800">
              {uploading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Uploading &amp; Auto-Seeding...
                </>
              ) : (
                <>
                  <Camera className="h-4 w-4" />
                  Take Photo with Camera
                </>
              )}
              <input
                type="file"
                accept="image/*"
                capture="environment"
                disabled={uploading}
                onChange={(e) => void handleFile(e)}
                className="hidden"
              />
            </label>

            <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50">
              <ImageIcon className="h-4 w-4" />
              Choose from Gallery
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={uploading}
                onChange={(e) => void handleFile(e)}
                className="hidden"
              />
            </label>
          </div>
        )}
      </div>
    </div>
  );
}
