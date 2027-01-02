// Phase 3: Result Entry, Dynamic Parameters, Auto-Flagging & PDF Report Generation.

import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  History,
  Loader2,
  Save,
  Search,
  Send,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import Layout from "../components/Layout";
import ResultImageUploadPanel from "../components/ResultImageUploadPanel";
import { useAuth } from "../context/AuthContext";
import type {
  ResultOrderSheet,
  ResultParameterRow,
  ResultQueueItem,
  ResultValueInput,
} from "../types";

const ORDER_STATUS_META: Record<string, { label: string; badge: string }> = {
  booked: {
    label: "Awaiting Processing",
    badge: "bg-sky-50 text-sky-800 border-sky-200",
  },
  draft: {
    label: "Draft",
    badge: "bg-amber-50 text-amber-800 border-amber-200",
  },
  reviewed: {
    label: "Awaiting Approval",
    badge: "bg-indigo-50 text-indigo-800 border-indigo-200",
  },
  approved: {
    label: "Approved",
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
  report_generated: {
    label: "Report Generated",
    badge: "bg-teal-50 text-teal-800 border-teal-200",
  },
};

const FLAG_META: Record<string, { label: string; badge: string }> = {
  low: { label: "Low", badge: "bg-rose-100 text-rose-800 border-rose-200" },
  high: { label: "High", badge: "bg-rose-100 text-rose-800 border-rose-200" },
  critical_low: {
    label: "Critical Low",
    badge: "bg-red-600 text-white border-red-700",
  },
  critical_high: {
    label: "Critical High",
    badge: "bg-red-600 text-white border-red-700",
  },
  abnormal: {
    label: "Abnormal",
    badge: "bg-amber-100 text-amber-900 border-amber-300",
  },
  normal: {
    label: "Normal",
    badge: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
};

const TITRE_OPTIONS = [
  "",
  "Negative",
  "1:20",
  "1:40",
  "1:80",
  "1:160",
  "1:320",
  "1:640",
];

const SEMI_QUANT_OPTIONS = ["", "Nil", "Trace", "+", "++", "+++", "++++", "Negative", "Positive"];

function formatDateTime(value: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function rowKey(p: ResultParameterRow): string {
  return `${p.test_id}::${p.parameter_code}`;
}

function computeLiveFlag(
  p: ResultParameterRow,
  rawVal: string
): string | null {
  const trimmed = rawVal.trim();
  if (!trimmed) return null;

  if (p.result_type === "numerical") {
    const num = Number(trimmed);
    if (Number.isNaN(num)) return null;
    if (p.critical_low != null && num <= p.critical_low) return "critical_low";
    if (p.critical_high != null && num >= p.critical_high) return "critical_high";
    if (p.lower_limit != null && num < p.lower_limit) return "low";
    if (p.upper_limit != null && num > p.upper_limit) return "high";
    if (p.lower_limit != null || p.upper_limit != null) return "normal";
    return null;
  }

  const lower = trimmed.toLowerCase();
  if (p.reference_text && lower === p.reference_text.trim().toLowerCase()) {
    return "normal";
  }
  if (
    lower.includes("non-reactive") ||
    lower.includes("non reactive") ||
    lower.includes("not detected") ||
    lower === "negative" ||
    lower === "nil" ||
    lower === "absent" ||
    lower === "normal"
  ) {
    return "normal";
  }
  if (
    lower.includes("positive") ||
    lower.includes("reactive") ||
    lower.includes("detected") ||
    lower.includes("present")
  ) {
    return "abnormal";
  }
  return null;
}

export default function Results() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedOrderIdParam = searchParams.get("order");

  const canEnter =
    user?.role === "administrator" ||
    user?.role === "technician" ||
    user?.role === "approver";
  const canApprove = user?.role === "administrator" || user?.role === "approver";

  // Queue state
  const [queue, setQueue] = useState<ResultQueueItem[]>([]);
  const [queueLoading, setQueueLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  // Sheet state
  const [sheet, setSheet] = useState<ResultOrderSheet | null>(null);
  const [sheetLoading, setSheetLoading] = useState(false);
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});
  const [draftRemarks, setDraftRemarks] = useState<Record<string, string>>({});
  const [changeReason, setChangeReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [showAudit, setShowAudit] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setQueueLoading(true);
    setError(null);
    try {
      const res = await api.listResultQueue({
        q: search.trim() || undefined,
        status: statusFilter,
      });
      setQueue(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load result queue.");
    } finally {
      setQueueLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    const t = window.setTimeout(() => void loadQueue(), 180);
    return () => window.clearTimeout(t);
  }, [loadQueue]);

  const hydrateDraft = (data: ResultOrderSheet) => {
    const vals: Record<string, string> = {};
    const rems: Record<string, string> = {};
    for (const p of data.parameters) {
      const k = rowKey(p);
      vals[k] =
        p.value_numeric != null
          ? String(p.value_numeric)
          : (p.value_text ?? "");
      rems[k] = p.remarks ?? "";
    }
    setDraftValues(vals);
    setDraftRemarks(rems);
  };

  const openOrder = useCallback(
    async (orderId: number) => {
      setSheetLoading(true);
      setError(null);
      setNotice(null);
      setSearchParams({ order: String(orderId) }, { replace: true });
      try {
        const data = await api.getResultOrderSheet(orderId);
        setSheet(data);
        hydrateDraft(data);
      } catch (err) {
        setError(
          err instanceof ApiError ? err.message : "Could not load order results."
        );
      } finally {
        setSheetLoading(false);
      }
    },
    [setSearchParams]
  );

  useEffect(() => {
    if (selectedOrderIdParam && !sheet && !sheetLoading) {
      const parsed = Number(selectedOrderIdParam);
      if (!Number.isNaN(parsed) && parsed > 0) {
        void openOrder(parsed);
      }
    }
  }, [selectedOrderIdParam, sheet, sheetLoading, openOrder]);

  const closeOrder = () => {
    setSheet(null);
    setSearchParams({}, { replace: true });
    setChangeReason("");
    setShowAudit(false);
    void loadQueue();
  };

  const groupedByDept = useMemo(() => {
    if (!sheet) return [];
    const deptMap = new Map<string, Map<string, ResultParameterRow[]>>();
    for (const p of sheet.parameters) {
      const dept = p.department || "OTHER";
      const testLabel = `${p.test_code} — ${p.test_name}`;
      if (!deptMap.has(dept)) deptMap.set(dept, new Map());
      const testMap = deptMap.get(dept)!;
      if (!testMap.has(testLabel)) testMap.set(testLabel, []);
      testMap.get(testLabel)!.push(p);
    }
    return Array.from(deptMap.entries()).map(([dept, testMap]) => ({
      dept,
      tests: Array.from(testMap.entries()).map(([testLabel, params]) => ({
        testLabel,
        params,
      })),
    }));
  }, [sheet]);

  const handleSave = async (action: "draft" | "submit_for_approval") => {
    if (!sheet) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const values: ResultValueInput[] = [];
      for (const p of sheet.parameters) {
        const k = rowKey(p);
        const raw = (draftValues[k] ?? "").trim();
        const remark = (draftRemarks[k] ?? "").trim() || null;
        if (p.result_type === "numerical") {
          if (raw === "") {
            values.push({
              order_item_id: p.order_item_id,
              test_id: p.test_id,
              parameter_id: p.parameter_id,
              parameter_code: p.parameter_code,
              value_numeric: null,
              value_text: null,
              remarks: remark,
            });
          } else {
            const num = Number(raw);
            if (Number.isNaN(num)) {
              throw new Error(
                `Invalid number for "${p.parameter_name}": "${raw}".`
              );
            }
            values.push({
              order_item_id: p.order_item_id,
              test_id: p.test_id,
              parameter_id: p.parameter_id,
              parameter_code: p.parameter_code,
              value_numeric: num,
              value_text: null,
              remarks: remark,
            });
          }
        } else {
          values.push({
            order_item_id: p.order_item_id,
            test_id: p.test_id,
            parameter_id: p.parameter_id,
            parameter_code: p.parameter_code,
            value_numeric: null,
            value_text: raw || null,
            remarks: remark,
          });
        }
      }

      const updated = await api.saveOrderResults(sheet.order_id, {
        values,
        action,
        reason: changeReason.trim() || undefined,
      });
      setSheet(updated);
      hydrateDraft(updated);
      setChangeReason("");
      setNotice(
        action === "submit_for_approval"
          ? "Results validated and submitted for Pathologist Approval."
          : "Draft results saved successfully."
      );
    } catch (err) {
      setError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "Failed to save results."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!sheet) return;
    setApproving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.approveOrderReport(sheet.order_id);
      setSheet(updated);
      hydrateDraft(updated);
      setNotice(
        `Report ${updated.report_code ?? updated.order_code} approved and immutable PDF snapshot generated.`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval failed.");
    } finally {
      setApproving(false);
    }
  };

  const handleDownloadPdf = async (orderId: number, code: string) => {
    setDownloading(true);
    setError(null);
    try {
      await api.downloadOrderPdf(orderId, `${code}.pdf`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "PDF download failed.");
    } finally {
      setDownloading(false);
    }
  };

  const isLocked =
    sheet != null &&
    (sheet.order_status === "approved" ||
      sheet.order_status === "report_generated") &&
    user?.role !== "administrator";

  if (sheet || sheetLoading) {
    const statusMeta = sheet
      ? ORDER_STATUS_META[sheet.order_status] ?? {
          label: sheet.order_status,
          badge: "bg-slate-100 text-slate-700 border-slate-300",
        }
      : null;

    return (
      <Layout
        title="Result Entry Workbench"
        subtitle={
          sheet
            ? `${sheet.patient_name} (${sheet.patient_code}) · ${sheet.report_code ?? sheet.order_code}`
            : "Loading order sheet..."
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={closeOrder}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Queue
            </button>
            {sheet && (
              <>
                <button
                  type="button"
                  onClick={() => setShowAudit((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  <History className="h-4 w-4" />
                  Audit ({sheet.audit_history.length})
                </button>
                <button
                  type="button"
                  disabled={downloading}
                  onClick={() =>
                    void handleDownloadPdf(
                      sheet.order_id,
                      sheet.report_code ?? sheet.order_code
                    )
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg border border-teal-600 bg-white px-3 py-2 text-sm font-semibold text-teal-700 hover:bg-teal-50 disabled:opacity-50"
                >
                  <Download className="h-4 w-4" />
                  {sheet.generated_reports.length > 0 ? "Download Final PDF" : "Preview Draft PDF"}
                </button>
              </>
            )}
          </div>
        }
      >
        {sheetLoading || !sheet ? (
          <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
            Loading dynamic parameters and reference intervals...
          </div>
        ) : (
          <div className="space-y-5">
            {error && (
              <div className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
                <span>{error}</span>
                <button type="button" onClick={() => setError(null)}>
                  <X className="h-4 w-4" />
                </button>
              </div>
            )}
            {notice && (
              <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
                <span>{notice}</span>
                <button type="button" onClick={() => setNotice(null)}>
                  <X className="h-4 w-4" />
                </button>
              </div>
            )}

            {/* Patient & Order Header Card */}
            <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 text-xs sm:grid-cols-2 lg:grid-cols-5">
              <div>
                <div className="text-slate-500">Patient</div>
                <div className="text-sm font-bold text-navy-900">
                  {sheet.patient_name}
                </div>
                <div className="text-slate-600">
                  {sheet.patient_code} · {sheet.patient_age ?? "—"} Y /{" "}
                  {sheet.patient_gender}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Order / Report ID</div>
                <div className="font-mono font-bold text-navy-900">
                  {sheet.order_code}
                </div>
                <div className="font-mono text-teal-700">
                  {sheet.report_code ?? "—"}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Referring Doctor</div>
                <div className="font-semibold text-slate-800">
                  {sheet.referring_doctor}
                </div>
                <div className="text-slate-500">
                  Visit: {sheet.visit_code ?? "—"}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Sample ID(s) & Status</div>
                <div className="font-mono font-semibold text-slate-800">
                  {sheet.sample_codes.length > 0
                    ? sheet.sample_codes.join(", ")
                    : "No sample yet"}
                </div>
                <div className="capitalize text-slate-500">
                  {sheet.sample_status.replace(/_/g, " ")}
                </div>
              </div>
              <div>
                <div className="text-slate-500">Workflow Status</div>
                <span
                  className={`mt-1 inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${statusMeta?.badge}`}
                >
                  {statusMeta?.label}
                </span>
                {sheet.approved_by_name && (
                  <div className="mt-1 text-slate-500">
                    By {sheet.approved_by_name}
                  </div>
                )}
              </div>
            </div>

            {isLocked && (
              <div className="rounded-lg border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-medium text-teal-900">
                This report is approved and locked to preserve the issued clinical version. Only an Administrator can create an amended revision.
              </div>
            )}

            {/* Dynamic Parameter Entry Tables */}
            {sheet.parameters.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-600">
                No itemized tests are linked to this order (legacy order). Create a new order with tests from Registration to enter parameter results.
              </div>
            ) : (
              groupedByDept.map((deptBlock) => (
                <div
                  key={deptBlock.dept}
                  className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
                >
                  <div className="bg-navy-900 px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-white">
                    Department of {deptBlock.dept}
                  </div>

                  {deptBlock.tests.map((tBlock) => {
                    let lastGroup: string | null = null;
                    return (
                      <div key={tBlock.testLabel} className="border-b border-slate-200 last:border-b-0">
                        <div className="bg-teal-50 px-4 py-2 text-xs font-bold text-teal-900">
                          {tBlock.testLabel}
                        </div>
                        <div className="overflow-x-auto">
                          <table className="min-w-full divide-y divide-slate-100 text-sm">
                            <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                              <tr>
                                <th className="px-4 py-2 text-left">Parameter</th>
                                <th className="px-4 py-2 text-left">Observed Value</th>
                                <th className="px-4 py-2 text-center">Flag</th>
                                <th className="px-4 py-2 text-center">Unit</th>
                                <th className="px-4 py-2 text-left">
                                  Biological Reference Interval
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {tBlock.params.map((p) => {
                                const showGroupHeader =
                                  Boolean(p.group_name) && p.group_name !== lastGroup;
                                if (p.group_name) lastGroup = p.group_name;
                                else lastGroup = null;

                                const k = rowKey(p);
                                const val = draftValues[k] ?? "";
                                const liveFlag = computeLiveFlag(p, val) ?? p.flag;
                                const fMeta = liveFlag ? FLAG_META[liveFlag] : null;
                                const isAbnormal =
                                  liveFlag != null &&
                                  ["low", "high", "critical_low", "critical_high", "abnormal"].includes(
                                    liveFlag
                                  );

                                return (
                                  <>
                                    {showGroupHeader && (
                                      <tr key={`${k}-grp`} className="bg-slate-100">
                                        <td
                                          colSpan={5}
                                          className="px-4 py-1.5 text-[11px] font-bold uppercase tracking-wide text-navy-900"
                                        >
                                          {p.group_name}
                                        </td>
                                      </tr>
                                    )}
                                    <tr
                                      key={k}
                                      className={isAbnormal ? "bg-rose-50/50" : "hover:bg-slate-50/70"}
                                    >
                                      <td className="px-4 py-2.5 text-sm font-medium text-slate-900">
                                        {p.group_name ? (
                                          <span className="pl-3">{p.parameter_name}</span>
                                        ) : (
                                          p.parameter_name
                                        )}
                                        <div className="pl-0 text-[10px] uppercase text-slate-400">
                                          {p.result_type.replace("_", " ")}
                                        </div>
                                      </td>
                                      <td className="px-4 py-2.5">
                                        {p.result_type === "titre" ? (
                                          <select
                                            disabled={!canEnter || isLocked}
                                            value={val}
                                            onChange={(e) =>
                                              setDraftValues((prev) => ({
                                                ...prev,
                                                [k]: e.target.value,
                                              }))
                                            }
                                            className="w-44 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm focus:border-teal-600 focus:outline-none disabled:bg-slate-100"
                                          >
                                            {TITRE_OPTIONS.map((opt) => (
                                              <option key={opt} value={opt}>
                                                {opt || "Select titre..."}
                                              </option>
                                            ))}
                                          </select>
                                        ) : p.result_type === "semi_quantitative" ? (
                                          <input
                                            list={`sq-${k}`}
                                            type="text"
                                            disabled={!canEnter || isLocked}
                                            value={val}
                                            onChange={(e) =>
                                              setDraftValues((prev) => ({
                                                ...prev,
                                                [k]: e.target.value,
                                              }))
                                            }
                                            placeholder="e.g. Nil / +"
                                            className="w-44 rounded-md border border-slate-300 px-2.5 py-1.5 text-sm focus:border-teal-600 focus:outline-none disabled:bg-slate-100"
                                          />
                                        ) : (
                                          <input
                                            type="text"
                                            inputMode={
                                              p.result_type === "numerical"
                                                ? "decimal"
                                                : "text"
                                            }
                                            disabled={!canEnter || isLocked}
                                            value={val}
                                            onChange={(e) =>
                                              setDraftValues((prev) => ({
                                                ...prev,
                                                [k]: e.target.value,
                                              }))
                                            }
                                            placeholder={
                                              p.result_type === "numerical"
                                                ? "Enter value"
                                                : "Enter result"
                                            }
                                            className={`w-44 rounded-md border px-2.5 py-1.5 text-sm focus:outline-none disabled:bg-slate-100 ${
                                              isAbnormal
                                                ? "border-rose-400 font-semibold text-rose-900 focus:border-rose-600"
                                                : "border-slate-300 focus:border-teal-600"
                                            }`}
                                          />
                                        )}
                                        {p.result_type === "semi_quantitative" && (
                                          <datalist id={`sq-${k}`}>
                                            {SEMI_QUANT_OPTIONS.filter(Boolean).map((opt) => (
                                              <option key={opt} value={opt} />
                                            ))}
                                          </datalist>
                                        )}
                                      </td>
                                      <td className="px-4 py-2.5 text-center">
                                        {fMeta ? (
                                          <span
                                            className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-semibold ${fMeta.badge}`}
                                          >
                                            {fMeta.label}
                                          </span>
                                        ) : (
                                          <span className="text-xs text-slate-400">—</span>
                                        )}
                                      </td>
                                      <td className="px-4 py-2.5 text-center text-xs text-slate-600">
                                        {p.unit ?? "—"}
                                      </td>
                                      <td className="px-4 py-2.5 text-xs">
                                        {p.reference_text ? (
                                          <span className="font-medium text-slate-700">
                                            {p.reference_text}
                                          </span>
                                        ) : (
                                          <span className="inline-flex items-center gap-1 text-amber-700">
                                            <AlertTriangle className="h-3.5 w-3.5" />
                                            Not configured (verify in Test Management)
                                          </span>
                                        )}
                                      </td>
                                    </tr>
                                  </>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ))
            )}

            {/* Action Bar */}
            {sheet.parameters.length > 0 && (canEnter || canApprove) && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <input
                  type="text"
                  value={changeReason}
                  onChange={(e) => setChangeReason(e.target.value)}
                  disabled={isLocked}
                  placeholder="Optional note / reason for result update (recorded in audit log)"
                  className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none disabled:bg-slate-100"
                />
                <div className="flex flex-wrap items-center gap-2">
                  {canEnter && !isLocked && (
                    <>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => void handleSave("draft")}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                      >
                        <Save className="h-4 w-4" />
                        {saving ? "Saving..." : "Save Draft"}
                      </button>
                      <button
                        type="button"
                        disabled={saving}
                        onClick={() => void handleSave("submit_for_approval")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                      >
                        <Send className="h-4 w-4" />
                        Submit for Approval
                      </button>
                    </>
                  )}
                  {canApprove &&
                    (sheet.order_status === "reviewed" ||
                      sheet.order_status === "draft") && (
                      <button
                        type="button"
                        disabled={approving}
                        onClick={() => void handleApprove()}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                      >
                        <ShieldCheck className="h-4 w-4" />
                        {approving ? "Approving..." : "Approve & Generate PDF"}
                      </button>
                    )}
                </div>
              </div>
            )}

            {/* Phase 4: Direct Image-to-Result Upload & AI Double-Check Verification */}
            <ResultImageUploadPanel
              orderId={sheet.order_id}
              canEdit={canEnter}
              onResultsAutoSeeded={() => {
                void openOrder(sheet.order_id);
              }}
              onApplyExtracted={(items) => {
                setDraftValues((prev) => {
                  const next = { ...prev };
                  for (const item of items) {
                    const param = sheet.parameters.find(
                      (p) => p.parameter_id === item.parameter_id
                    );
                    if (!param) continue;
                    const k = rowKey(param);
                    if (item.value_numeric !== null && item.value_numeric !== undefined) {
                      next[k] = String(item.value_numeric);
                    } else if (item.value_text) {
                      next[k] = item.value_text;
                    }
                  }
                  return next;
                });
                setNotice(
                  "Applied extracted values from image — please review and click Save before approving."
                );
              }}
            />

            {/* Preserved Generated Report Versions */}
            {sheet.generated_reports.length > 0 && (
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-navy-900">
                  <FileText className="h-4 w-4 text-teal-600" />
                  Preserved Approved Report Versions
                </h3>
                <div className="space-y-2">
                  {sheet.generated_reports.map((rep) => (
                    <div
                      key={rep.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-mono font-bold text-navy-900">
                          {rep.pdf_filename}
                        </span>{" "}
                        · Approved by {rep.approved_by_name ?? "—"} on{" "}
                        {formatDateTime(rep.approved_at)}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {rep.share_token && (
                          <a
                            href={`/r/${rep.share_token}`}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 rounded border border-sky-600 bg-white px-2.5 py-1 font-semibold text-sky-700 hover:bg-sky-50"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            Online QR Link
                          </a>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            void api.downloadReportVersionPdf(rep.id, rep.pdf_filename)
                          }
                          className="inline-flex items-center gap-1 rounded border border-teal-600 bg-white px-2.5 py-1 font-semibold text-teal-700 hover:bg-teal-50"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download v{rep.version}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Audit History Drawer */}
            {showAudit && (
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                <h3 className="mb-3 text-sm font-bold text-navy-900">
                  Result Change Audit History
                </h3>
                {sheet.audit_history.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No result changes recorded yet.
                  </p>
                ) : (
                  <div className="max-h-64 overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-100 text-xs">
                      <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                        <tr>
                          <th className="px-3 py-2">When</th>
                          <th className="px-3 py-2">Staff</th>
                          <th className="px-3 py-2">Parameter</th>
                          <th className="px-3 py-2">Old → New</th>
                          <th className="px-3 py-2">Reason</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {sheet.audit_history.map((a) => (
                          <tr key={a.id}>
                            <td className="whitespace-nowrap px-3 py-1.5 text-slate-500">
                              {formatDateTime(a.created_at)}
                            </td>
                            <td className="px-3 py-1.5 font-medium text-slate-800">
                              {a.staff_name} ({a.staff_role})
                            </td>
                            <td className="px-3 py-1.5">{a.parameter_name}</td>
                            <td className="px-3 py-1.5 font-mono">
                              {a.old_value ?? "—"} →{" "}
                              <span className="font-bold text-navy-900">
                                {a.new_value ?? "—"}
                              </span>
                            </td>
                            <td className="px-3 py-1.5 text-slate-600">
                              {a.reason ?? "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </Layout>
    );
  }

  // Queue View
  return (
    <Layout
      title="Result Entry"
      subtitle="Enter dynamic test results, review automatic flags, approve reports, and download PDFs."
    >
      <div className="space-y-4">
        {error && (
          <div className="flex items-center justify-between rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <span>{error}</span>
            <button type="button" onClick={() => setError(null)}>
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search patient, Patient ID, Order ID, or Report ID..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700"
          >
            <option value="all">All Statuses</option>
            <option value="booked">Awaiting Processing</option>
            <option value="draft">Draft</option>
            <option value="reviewed">Awaiting Approval</option>
            <option value="completed">Approved / Report Generated</option>
          </select>
        </div>

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {queueLoading ? (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
              Loading orders...
            </div>
          ) : queue.length === 0 ? (
            <div className="px-6 py-16 text-center text-sm text-slate-500">
              No matching orders found for result entry.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Order / Report</th>
                    <th className="px-4 py-3">Patient</th>
                    <th className="px-4 py-3">Tests & Doctor</th>
                    <th className="px-4 py-3">Sample</th>
                    <th className="px-4 py-3">Progress</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {queue.map((item) => {
                    const meta = ORDER_STATUS_META[item.order_status] ?? {
                      label: item.order_status,
                      badge: "bg-slate-100 text-slate-700 border-slate-300",
                    };
                    return (
                      <tr key={item.order_id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 align-top">
                          <div className="font-mono text-xs font-bold text-navy-900">
                            {item.order_code}
                          </div>
                          <div className="font-mono text-[11px] text-teal-700">
                            {item.report_code ?? "—"}
                          </div>
                        </td>
                        <td className="px-4 py-3 align-top">
                          <div className="font-medium text-navy-900">
                            {item.patient_name}
                          </div>
                          <div className="text-xs text-slate-500">
                            {item.patient_code} · {item.patient_age ?? "—"}Y /{" "}
                            {item.patient_gender}
                          </div>
                        </td>
                        <td className="px-4 py-3 align-top text-xs">
                          <div className="font-medium text-slate-800">
                            {item.test_names.length > 0
                              ? item.test_names.join(", ")
                              : "Legacy order (no items)"}
                          </div>
                          <div className="text-slate-500">{item.referring_doctor}</div>
                        </td>
                        <td className="px-4 py-3 align-top text-xs">
                          <div className="font-mono text-slate-700">
                            {item.sample_codes.length > 0
                              ? item.sample_codes.join(", ")
                              : "—"}
                          </div>
                          <div className="capitalize text-slate-500">
                            {item.sample_status.replace(/_/g, " ")}
                          </div>
                        </td>
                        <td className="px-4 py-3 align-top text-xs">
                          <div className="font-semibold text-slate-800">
                            {item.entered_parameters} / {item.total_parameters}
                          </div>
                          {item.abnormal_count > 0 && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-700">
                              <AlertTriangle className="h-3 w-3" />
                              {item.abnormal_count} flagged
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 align-top">
                          <span
                            className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badge}`}
                          >
                            {meta.label}
                          </span>
                        </td>
                        <td className="px-4 py-3 align-top text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void openOrder(item.order_id)}
                              className="inline-flex items-center gap-1 rounded-md bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              {item.order_status === "booked"
                                ? "Enter Results"
                                : "Open Sheet"}
                            </button>
                            {item.has_generated_report && (
                              <button
                                type="button"
                                onClick={() =>
                                  void handleDownloadPdf(
                                    item.order_id,
                                    item.report_code ?? item.order_code
                                  )
                                }
                                title="Download final PDF"
                                className="rounded-md border border-slate-300 p-1.5 text-slate-600 hover:bg-slate-100"
                              >
                                <Download className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
