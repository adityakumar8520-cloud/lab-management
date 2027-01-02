// Public mobile-friendly verified online report viewer (reached via unique per-report QR code).

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CheckCircle2, Download, AlertTriangle, Loader2 } from "lucide-react";
import { api } from "../api/client";
import type { PublicReportView } from "../types";

const FLAG_STYLES: Record<string, string> = {
  low: "bg-amber-100 text-amber-800",
  high: "bg-red-100 text-red-800",
  critical_low: "bg-red-600 text-white",
  critical_high: "bg-red-600 text-white",
  abnormal: "bg-amber-100 text-amber-800",
  normal: "bg-emerald-100 text-emerald-800",
};

function formatDate(val: string | null | undefined) {
  if (!val) return "—";
  const d = new Date(val);
  if (Number.isNaN(d.getTime())) return val;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function PublicReport() {
  const { token = "" } = useParams<{ token: string }>();
  const [report, setReport] = useState<PublicReportView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getPublicReport(token)
      .then(setReport)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Report could not be loaded.")
      )
      .finally(() => setLoading(false));
  }, [token]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin" />
          Verifying online report...
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
        <div className="w-full max-w-md rounded-2xl border border-red-200 bg-white p-6 text-center shadow-sm">
          <AlertTriangle className="mx-auto h-8 w-8 text-red-600" />
          <h1 className="mt-3 text-lg font-bold text-slate-900">
            Invalid or Expired Report Link
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            {error || "This QR code does not match any verified laboratory report."}
          </p>
        </div>
      </div>
    );
  }

  const accent = report.lab.report_accent_color || "#0f766e";
  const addressLine = [
    report.lab.address,
    report.lab.city,
    report.lab.state,
    report.lab.pin_code,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="min-h-screen bg-slate-100 px-3 py-6 sm:px-6">
      <div className="mx-auto max-w-3xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        {/* Accent top bar */}
        <div className="h-2 w-full" style={{ backgroundColor: accent }} />

        <div className="p-5 sm:p-8">
          {/* Verified Badge + PDF Download */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="h-4 w-4" />
              Verified Authentic Report
            </div>
            <a
              href={api.getPublicReportPdfUrl(report.share_token)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:opacity-90"
              style={{ backgroundColor: accent }}
            >
              <Download className="h-3.5 w-3.5" />
              Download Official PDF
            </a>
          </div>

          {/* Configurable Lab Branding */}
          {(report.lab.lab_name || report.lab.logo_data_url) && (
            <div className="mt-5 flex items-center gap-4">
              {report.lab.logo_data_url && (
                <img
                  src={report.lab.logo_data_url}
                  alt={report.lab.lab_name}
                  className="h-14 w-14 object-contain"
                />
              )}
              <div>
                {report.lab.lab_name && (
                  <h1 className="text-xl font-bold text-slate-900">
                    {report.lab.lab_name}
                  </h1>
                )}
                {report.lab.tagline && (
                  <p className="text-xs font-semibold" style={{ color: accent }}>
                    {report.lab.tagline}
                  </p>
                )}
                {addressLine && (
                  <p className="mt-0.5 text-xs text-slate-500">{addressLine}</p>
                )}
              </div>
            </div>
          )}

          {/* Patient & Report Summary */}
          <div className="mt-5 grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-2">
            <div>
              <span className="font-semibold text-slate-500">Patient Name: </span>
              <span className="font-bold text-slate-900">{report.patient.name}</span>
            </div>
            <div>
              <span className="font-semibold text-slate-500">Report ID: </span>
              <span className="font-mono font-bold text-slate-900">
                {report.report_code}
              </span>
            </div>
            <div>
              <span className="font-semibold text-slate-500">Age / Sex: </span>
              <span className="text-slate-800">
                {report.patient.age ?? "—"} Yrs / {report.patient.gender}
              </span>
            </div>
            <div>
              <span className="font-semibold text-slate-500">Order ID: </span>
              <span className="font-mono text-slate-800">{report.order.order_code}</span>
            </div>
            <div>
              <span className="font-semibold text-slate-500">Referring Doctor: </span>
              <span className="text-slate-800">{report.order.referring_doctor}</span>
            </div>
            <div>
              <span className="font-semibold text-slate-500">Approved On: </span>
              <span className="text-slate-800">{formatDate(report.approved_at)}</span>
            </div>
          </div>

          {/* Results Table */}
          <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[520px] border-collapse text-left text-xs">
              <thead>
                <tr className="bg-slate-900 text-white">
                  <th className="px-3 py-2.5 font-semibold">Parameter</th>
                  <th className="px-3 py-2.5 font-semibold">Result</th>
                  <th className="px-3 py-2.5 font-semibold">Status</th>
                  <th className="px-3 py-2.5 font-semibold">Unit</th>
                  <th className="px-3 py-2.5 font-semibold">Ref. Range</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {report.parameters.map((p, idx) => {
                  const val =
                    p.value_numeric !== null && p.value_numeric !== undefined
                      ? String(p.value_numeric)
                      : p.value_text || "—";
                  const flagKey = (p.flag || "").toLowerCase();
                  return (
                    <tr key={`${p.parameter_name}-${idx}`} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-900">{p.parameter_name}</div>
                        {p.test_name && (
                          <div className="text-[10px] text-slate-500">{p.test_name}</div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 font-semibold text-slate-900">{val}</td>
                      <td className="px-3 py-2.5">
                        {flagKey ? (
                          <span
                            className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                              FLAG_STYLES[flagKey] || "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {flagKey.replace("_", " ")}
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">{p.unit || "—"}</td>
                      <td className="px-3 py-2.5 text-slate-600">
                        {p.reference_text || "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Signatory & Disclaimer */}
          <div className="mt-6 flex flex-wrap items-end justify-between gap-4 border-t border-slate-200 pt-4 text-xs">
            <p className="max-w-md text-[11px] italic text-slate-500">
              {report.lab.report_disclaimer ||
                "Clinical correlation is recommended. Values should be interpreted by a qualified physician."}
            </p>
            {(report.approved_by_name || report.approved_by_designation) && (
              <div className="text-right">
                {report.approved_by_name && (
                  <div className="font-bold text-slate-900">
                    {report.approved_by_name}
                  </div>
                )}
                {report.approved_by_qualification && (
                  <div className="text-slate-600">{report.approved_by_qualification}</div>
                )}
                {report.approved_by_designation && (
                  <div className="text-slate-600">{report.approved_by_designation}</div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
