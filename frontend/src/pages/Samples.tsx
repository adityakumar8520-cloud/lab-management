// Phase 2: Sample Management & Tracking workbench.

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Barcode,
  CheckCircle2,
  Clock,
  Copy,
  Eye,
  FlaskConical,
  Loader2,
  PackageCheck,
  Plus,
  Printer,
  RefreshCw,
  RotateCcw,
  Search,
  TestTube2,
  X,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type {
  SampleDetail,
  SampleOrderCandidate,
  SamplePriority,
  SampleRecord,
  SampleStats,
  SampleStatus,
} from "../types";

const STATUS_META: Record<
  SampleStatus,
  { label: string; badge: string; short: string }
> = {
  pending_collection: {
    label: "Pending Collection",
    short: "Pending",
    badge: "bg-slate-100 text-slate-700 border-slate-300",
  },
  collected: {
    label: "Collected",
    short: "Collected",
    badge: "bg-sky-50 text-sky-700 border-sky-200",
  },
  received: {
    label: "Received in Lab",
    short: "Received",
    badge: "bg-indigo-50 text-indigo-700 border-indigo-200",
  },
  in_processing: {
    label: "In Processing",
    short: "Processing",
    badge: "bg-amber-50 text-amber-800 border-amber-200",
  },
  completed: {
    label: "Completed",
    short: "Completed",
    badge: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  rejected: {
    label: "Rejected",
    short: "Rejected",
    badge: "bg-rose-50 text-rose-700 border-rose-200",
  },
};

const PRIORITY_BADGE: Record<SamplePriority, string> = {
  routine: "bg-slate-100 text-slate-700",
  urgent: "bg-amber-100 text-amber-800",
  stat: "bg-rose-100 text-rose-800",
};

const REJECTION_PRESETS = [
  "Hemolyzed specimen",
  "Clotted sample",
  "Insufficient sample volume",
  "Incorrect container / additive",
  "Unlabeled or mislabeled container",
  "Contaminated specimen",
  "Delayed transit / degraded sample",
];

const CONTAINER_OPTIONS = [
  "EDTA Tube (Purple)",
  "SST / Gel Tube (Yellow)",
  "Plain Tube (Red)",
  "Sodium Fluoride (Grey)",
  "Sodium Citrate (Blue)",
  "Sterile Urine Container",
  "Sterile Stool Container",
  "Swab / Transport Media",
  "Other",
];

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

function emptyStats(): SampleStats {
  return {
    total_samples: 0,
    pending_collection: 0,
    collected: 0,
    received: 0,
    in_processing: 0,
    completed: 0,
    rejected: 0,
    delayed_count: 0,
    orders_without_samples: 0,
  };
}

export default function Samples() {
  const { user } = useAuth();
  const canLabProcess =
    user?.role === "administrator" ||
    user?.role === "technician" ||
    user?.role === "approver";
  const canCreateOrCollect =
    user?.role === "administrator" ||
    user?.role === "receptionist" ||
    user?.role === "technician";

  const [samples, setSamples] = useState<SampleRecord[]>([]);
  const [stats, setStats] = useState<SampleStats>(emptyStats());
  const [pendingOrders, setPendingOrders] = useState<SampleOrderCandidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [actionId, setActionId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [priorityFilter, setPriorityFilter] = useState<string>("all");
  const [delayedOnly, setDelayedOnly] = useState(false);

  // Modals / Detail Drawer
  const [detail, setDetail] = useState<SampleDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [rejectTarget, setRejectTarget] = useState<SampleRecord | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectSubmitting, setRejectSubmitting] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [createOrderId, setCreateOrderId] = useState("");
  const [createSpecimen, setCreateSpecimen] = useState("Whole Blood (EDTA)");
  const [createContainer, setCreateContainer] = useState("EDTA Tube (Purple)");
  const [createPriority, setCreatePriority] = useState<SamplePriority>("routine");
  const [createVolume, setCreateVolume] = useState("");
  const [createLocation, setCreateLocation] = useState("");
  const [createNotes, setCreateNotes] = useState("");
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [allActiveOrders, setAllActiveOrders] = useState<
    { id: number; order_code: string; patient_name: string }[]
  >([]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sampleRes, pendingRes] = await Promise.all([
        api.listSamples({
          q: search.trim() || undefined,
          status: statusFilter,
          priority: priorityFilter,
          delayed_only: delayedOnly,
        }),
        api.listPendingSampleOrders(),
      ]);
      setSamples(sampleRes.items);
      setStats(sampleRes.stats);
      setPendingOrders(pendingRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load samples.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, priorityFilter, delayedOnly]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadData();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  const openDetail = async (sampleId: number) => {
    setDetailLoading(true);
    setError(null);
    try {
      const data = await api.getSampleDetail(sampleId);
      setDetail(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load sample details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const handleTransition = async (sample: SampleRecord, nextStatus: SampleStatus) => {
    setActionId(sample.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateSampleStatus(sample.id, { status: nextStatus });
      setNotice(
        `Sample ${updated.sample_code} moved to ${STATUS_META[updated.status].label}.`
      );
      if (detail?.id === updated.id) {
        setDetail(updated);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    } finally {
      setActionId(null);
    }
  };

  const handleRejectSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!rejectTarget || !rejectReason.trim()) return;
    setRejectSubmitting(true);
    setError(null);
    try {
      const updated = await api.updateSampleStatus(rejectTarget.id, {
        status: "rejected",
        rejection_reason: rejectReason.trim(),
      });
      setNotice(`Sample ${updated.sample_code} marked as rejected.`);
      setRejectTarget(null);
      setRejectReason("");
      if (detail?.id === updated.id) {
        setDetail(updated);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rejection failed.");
    } finally {
      setRejectSubmitting(false);
    }
  };

  const handleRecollect = async (sample: SampleRecord) => {
    setActionId(sample.id);
    setError(null);
    setNotice(null);
    try {
      const recollection = await api.recollectSample(sample.id, {
        priority: "urgent",
        notes: `Recollection requested after rejecting ${sample.sample_code}.`,
      });
      setNotice(
        `Created recollection sample ${recollection.sample_code} for ${sample.patient_name}.`
      );
      setDetail(recollection);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create recollection.");
    } finally {
      setActionId(null);
    }
  };

  const handleSyncPending = async () => {
    setSyncing(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.syncPendingOrderSamples();
      setNotice(
        res.created_count > 0
          ? `Generated ${res.created_count} sample tube(s) from pending orders.`
          : "All active orders already have sample records."
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate samples.");
    } finally {
      setSyncing(false);
    }
  };

  const handleGenerateForOrder = async (orderId: number, orderCode: string) => {
    setSyncing(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.generateSamplesForOrder(orderId);
      setNotice(
        `Generated ${res.created_count} sample tube(s) for order ${orderCode}.`
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to generate sample.");
    } finally {
      setSyncing(false);
    }
  };

  const openCreateModal = async () => {
    setShowCreateModal(true);
    setError(null);
    try {
      const res = await api.listOrders();
      setAllActiveOrders(
        res.items.map((o) => ({
          id: o.id,
          order_code: o.order_code,
          patient_name: o.patient_name,
        }))
      );
      if (res.items.length > 0 && !createOrderId) {
        setCreateOrderId(String(res.items[0].id));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load orders.");
    }
  };

  const handleCreateSample = async (e: FormEvent) => {
    e.preventDefault();
    if (!createOrderId || !createSpecimen.trim()) return;
    setCreateSubmitting(true);
    setError(null);
    try {
      const created = await api.createSample({
        order_id: Number(createOrderId),
        specimen_type: createSpecimen.trim(),
        container_type: createContainer,
        priority: createPriority,
        volume_ml: createVolume ? Number(createVolume) : null,
        storage_location: createLocation.trim() || null,
        collection_notes: createNotes.trim() || null,
      });
      setNotice(`Registered sample ${created.sample_code}.`);
      setShowCreateModal(false);
      setCreateVolume("");
      setCreateLocation("");
      setCreateNotes("");
      setDetail(created);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to register sample.");
    } finally {
      setCreateSubmitting(false);
    }
  };

  const copyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setNotice(`Copied sample ID ${code} to clipboard.`);
    } catch {
      setNotice(`Sample ID: ${code}`);
    }
  };

  const printLabel = (sample: SampleRecord) => {
    const win = window.open("", "_blank", "width=420,height=260");
    if (!win) return;
    win.document.write(`
      <html>
        <head>
          <title>Label - ${sample.sample_code}</title>
          <style>
            body { font-family: Arial, sans-serif; margin: 16px; color: #0f172a; }
            .label { border: 2px solid #0f172a; border-radius: 6px; padding: 12px; }
            .code { font-family: monospace; font-size: 20px; font-weight: bold; letter-spacing: 2px; margin: 6px 0; }
            .bars { font-family: monospace; font-size: 24px; letter-spacing: -1px; margin: 4px 0 8px; }
            .meta { font-size: 12px; line-height: 1.4; }
          </style>
        </head>
        <body>
          <div class="label">
            <div style="font-size:11px;font-weight:bold;text-transform:uppercase;color:#0f766e;">LabPulse Specimen Label</div>
            <div class="code">${sample.sample_code}</div>
            <div class="bars">|| ||| | || ||| || ||| | |||</div>
            <div class="meta">
              <strong>${sample.patient_name}</strong> (${sample.patient_code})<br/>
              Order: ${sample.order_code} · Priority: ${sample.priority.toUpperCase()}<br/>
              Specimen: ${sample.specimen_type}<br/>
              Container: ${sample.container_type ?? "—"}
            </div>
          </div>
          <script>window.onload = () => { window.print(); }</script>
        </body>
      </html>
    `);
    win.document.close();
  };

  const kpiCards = [
    {
      label: "Pending Collection",
      value: stats.pending_collection,
      tone: "text-slate-800",
      filter: "pending_collection",
    },
    {
      label: "Collected",
      value: stats.collected,
      tone: "text-sky-700",
      filter: "collected",
    },
    {
      label: "Received",
      value: stats.received,
      tone: "text-indigo-700",
      filter: "received",
    },
    {
      label: "In Processing",
      value: stats.in_processing,
      tone: "text-amber-700",
      filter: "in_processing",
    },
    {
      label: "Completed",
      value: stats.completed,
      tone: "text-emerald-700",
      filter: "completed",
    },
    {
      label: "Rejected",
      value: stats.rejected,
      tone: "text-rose-700",
      filter: "rejected",
    },
  ];

  return (
    <Layout
      title="Sample Management"
      subtitle="Track specimen collection, barcode IDs, receipt, processing, rejections, and delayed alerts."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
          {canCreateOrCollect && (
            <>
              <button
                type="button"
                onClick={handleSyncPending}
                disabled={syncing || pendingOrders.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg border border-teal-600 bg-white px-3 py-2 text-sm font-medium text-teal-700 hover:bg-teal-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {syncing ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Barcode className="h-4 w-4" />
                )}
                Sync Pending ({pendingOrders.length})
              </button>
              <button
                type="button"
                onClick={() => void openCreateModal()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-teal-700"
              >
                <Plus className="h-4 w-4" />
                Register Sample
              </button>
            </>
          )}
        </div>
      }
    >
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

        {/* KPI Cards */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-7">
          {kpiCards.map((card) => {
            const active = !delayedOnly && statusFilter === card.filter;
            return (
              <button
                key={card.label}
                type="button"
                onClick={() => {
                  setDelayedOnly(false);
                  setStatusFilter(active ? "all" : card.filter);
                }}
                className={[
                  "rounded-xl border bg-white p-3.5 text-left transition",
                  active
                    ? "border-teal-500 ring-2 ring-teal-500/20"
                    : "border-slate-200 hover:border-slate-300",
                ].join(" ")}
              >
                <div className="text-xs font-medium text-slate-500">{card.label}</div>
                <div className={`mt-1 text-2xl font-bold ${card.tone}`}>{card.value}</div>
              </button>
            );
          })}

          <button
            type="button"
            onClick={() => {
              setDelayedOnly((prev) => !prev);
              setStatusFilter("all");
            }}
            className={[
              "rounded-xl border p-3.5 text-left transition",
              delayedOnly
                ? "border-rose-500 bg-rose-50 ring-2 ring-rose-500/20"
                : stats.delayed_count > 0
                  ? "border-amber-300 bg-amber-50 hover:border-amber-400"
                  : "border-slate-200 bg-white hover:border-slate-300",
            ].join(" ")}
          >
            <div className="flex items-center gap-1 text-xs font-medium text-amber-800">
              <AlertTriangle className="h-3.5 w-3.5" />
              Delayed
            </div>
            <div className="mt-1 text-2xl font-bold text-amber-800">
              {stats.delayed_count}
            </div>
          </button>
        </div>

        {/* Orders waiting for sample generation */}
        {pendingOrders.length > 0 && canCreateOrCollect && (
          <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-sky-900">
                <TestTube2 className="h-4 w-4 text-sky-700" />
                <span>
                  {pendingOrders.length} active order(s) have no physical sample tubes yet
                </span>
              </div>
              <button
                type="button"
                onClick={handleSyncPending}
                disabled={syncing}
                className="rounded-md bg-sky-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-800 disabled:opacity-50"
              >
                Generate All Missing Samples
              </button>
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {pendingOrders.slice(0, 6).map((ord) => (
                <div
                  key={ord.order_id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-sky-200 bg-white px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-navy-900">
                      {ord.order_code} · {ord.patient_name}
                    </div>
                    <div className="truncate text-slate-500">
                      {ord.test_names.length > 0
                        ? ord.test_names.join(", ")
                        : "Legacy order (no item rows)"}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleGenerateForOrder(ord.order_id, ord.order_code)}
                    disabled={syncing}
                    className="shrink-0 rounded border border-teal-600 px-2 py-1 font-medium text-teal-700 hover:bg-teal-50"
                  >
                    Generate
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Filter bar */}
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search sample ID, order ID, patient, phone, or specimen..."
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-teal-500 focus:outline-none"
          >
            <option value="all">All Statuses</option>
            {Object.entries(STATUS_META).map(([key, meta]) => (
              <option key={key} value={key}>
                {meta.label}
              </option>
            ))}
          </select>

          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-teal-500 focus:outline-none"
          >
            <option value="all">All Priorities</option>
            <option value="routine">Routine</option>
            <option value="urgent">Urgent</option>
            <option value="stat">STAT</option>
          </select>
        </div>

        {/* Samples Table */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {loading ? (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
              <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
              Loading samples...
            </div>
          ) : samples.length === 0 ? (
            <div className="px-6 py-16 text-center">
              <TestTube2 className="mx-auto h-10 w-10 text-slate-300" />
              <div className="mt-3 text-base font-semibold text-navy-900">
                No matching samples found
              </div>
              <p className="mt-1 text-sm text-slate-500">
                {pendingOrders.length > 0
                  ? "Use Sync Pending above to generate barcode-ready sample tubes from active orders."
                  : "Register a sample tube or clear your active filters."}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Sample ID</th>
                    <th className="px-4 py-3">Patient / Order</th>
                    <th className="px-4 py-3">Specimen & Container</th>
                    <th className="px-4 py-3">Priority</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Timestamps</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {samples.map((s) => {
                    const meta = STATUS_META[s.status];
                    const busy = actionId === s.id;
                    return (
                      <tr key={s.id} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 align-top">
                          <div className="flex items-center gap-1.5 font-mono text-xs font-bold text-navy-900">
                            <span>{s.sample_code}</span>
                            <button
                              type="button"
                              onClick={() => void copyCode(s.sample_code)}
                              title="Copy Sample ID"
                              className="text-slate-400 hover:text-teal-600"
                            >
                              <Copy className="h-3.5 w-3.5" />
                            </button>
                          </div>
                          {s.is_recollection && (
                            <span className="mt-1 inline-block rounded bg-purple-100 px-1.5 py-0.5 text-[10px] font-semibold text-purple-800">
                              Recollection
                            </span>
                          )}
                          {s.is_delayed && (
                            <span className="mt-1 inline-flex items-center gap-1 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                              <Clock className="h-3 w-3" />
                              Delayed
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3 align-top">
                          <div className="font-medium text-navy-900">{s.patient_name}</div>
                          <div className="text-xs text-slate-500">
                            {s.patient_code} · {s.order_code}
                          </div>
                        </td>
                        <td className="px-4 py-3 align-top">
                          <div className="font-medium text-slate-800">{s.specimen_type}</div>
                          <div className="text-xs text-slate-500">
                            {s.container_type || "Standard container"}
                          </div>
                          {s.linked_tests.length > 0 && (
                            <div className="mt-1 text-[11px] text-teal-700">
                              {s.linked_tests.map((t) => t.test_code).join(", ")}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 align-top">
                          <span
                            className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${PRIORITY_BADGE[s.priority]}`}
                          >
                            {s.priority}
                          </span>
                        </td>
                        <td className="px-4 py-3 align-top">
                          <span
                            className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badge}`}
                          >
                            {meta.short}
                          </span>
                          {s.rejection_reason && (
                            <div className="mt-1 max-w-[180px] text-[11px] text-rose-700">
                              {s.rejection_reason}
                            </div>
                          )}
                        </td>
                        <td className="px-4 py-3 align-top text-xs text-slate-500">
                          <div>Created: {formatDateTime(s.created_at)}</div>
                          {s.collected_at && (
                            <div>Collected: {formatDateTime(s.collected_at)}</div>
                          )}
                          {s.received_at && (
                            <div>Received: {formatDateTime(s.received_at)}</div>
                          )}
                        </td>
                        <td className="px-4 py-3 align-top text-right">
                          <div className="flex flex-wrap items-center justify-end gap-1.5">
                            {s.status === "pending_collection" && canCreateOrCollect && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleTransition(s, "collected")}
                                className="inline-flex items-center gap-1 rounded bg-sky-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Collect
                              </button>
                            )}
                            {s.status === "collected" && canCreateOrCollect && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleTransition(s, "received")}
                                className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                              >
                                <PackageCheck className="h-3.5 w-3.5" />
                                Receive
                              </button>
                            )}
                            {s.status === "received" && canLabProcess && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleTransition(s, "in_processing")}
                                className="inline-flex items-center gap-1 rounded bg-amber-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
                              >
                                <FlaskConical className="h-3.5 w-3.5" />
                                Process
                              </button>
                            )}
                            {s.status === "in_processing" && canLabProcess && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleTransition(s, "completed")}
                                className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Complete
                              </button>
                            )}
                            {s.status !== "completed" &&
                              s.status !== "rejected" &&
                              canCreateOrCollect && (
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => {
                                    setRejectTarget(s);
                                    setRejectReason("");
                                  }}
                                  className="inline-flex items-center gap-1 rounded border border-rose-300 px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                                >
                                  <XCircle className="h-3.5 w-3.5" />
                                  Reject
                                </button>
                              )}
                            {s.status === "rejected" && canCreateOrCollect && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleRecollect(s)}
                                className="inline-flex items-center gap-1 rounded bg-purple-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-purple-700 disabled:opacity-50"
                              >
                                <RotateCcw className="h-3.5 w-3.5" />
                                Recollect
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => printLabel(s)}
                              title="Print barcode label"
                              className="rounded border border-slate-300 p-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Printer className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void openDetail(s.id)}
                              title="View sample details & timeline"
                              className="rounded border border-slate-300 p-1 text-slate-600 hover:bg-slate-100"
                            >
                              <Eye className="h-3.5 w-3.5" />
                            </button>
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

      {/* Reject Sample Modal */}
      {rejectTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-navy-900">Reject Sample</h2>
              <button type="button" onClick={() => setRejectTarget(null)}>
                <X className="h-5 w-5 text-slate-500" />
              </button>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Sample <span className="font-mono font-semibold">{rejectTarget.sample_code}</span>{" "}
              for {rejectTarget.patient_name}
            </p>

            <form onSubmit={(e) => void handleRejectSubmit(e)} className="mt-4 space-y-4">
              <div>
                <div className="mb-1.5 text-xs font-medium text-slate-600">
                  Quick reasons
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {REJECTION_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setRejectReason(preset)}
                      className="rounded-full border border-slate-300 px-2.5 py-1 text-xs text-slate-700 hover:border-rose-400 hover:bg-rose-50 hover:text-rose-700"
                    >
                      {preset}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Rejection Reason *
                </label>
                <textarea
                  required
                  rows={3}
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder="Describe why this specimen is rejected..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-rose-500 focus:outline-none"
                />
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setRejectTarget(null)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={rejectSubmitting || !rejectReason.trim()}
                  className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  {rejectSubmitting ? "Rejecting..." : "Confirm Rejection"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Manual Register Sample Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-lg rounded-xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-navy-900">Register Sample Tube</h2>
              <button type="button" onClick={() => setShowCreateModal(false)}>
                <X className="h-5 w-5 text-slate-500" />
              </button>
            </div>
            <form onSubmit={(e) => void handleCreateSample(e)} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Order *
                </label>
                <select
                  required
                  value={createOrderId}
                  onChange={(e) => setCreateOrderId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">Select an order...</option>
                  {allActiveOrders.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.order_code} — {o.patient_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Specimen Type *
                  </label>
                  <input
                    type="text"
                    required
                    value={createSpecimen}
                    onChange={(e) => setCreateSpecimen(e.target.value)}
                    placeholder="e.g. Whole Blood (EDTA)"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Container
                  </label>
                  <select
                    value={createContainer}
                    onChange={(e) => setCreateContainer(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    {CONTAINER_OPTIONS.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Priority
                  </label>
                  <select
                    value={createPriority}
                    onChange={(e) => setCreatePriority(e.target.value as SamplePriority)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="routine">Routine</option>
                    <option value="urgent">Urgent</option>
                    <option value="stat">STAT</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Volume (mL)
                  </label>
                  <input
                    type="number"
                    step="0.1"
                    min="0"
                    value={createVolume}
                    onChange={(e) => setCreateVolume(e.target.value)}
                    placeholder="e.g. 3.0"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Storage Rack
                  </label>
                  <input
                    type="text"
                    value={createLocation}
                    onChange={(e) => setCreateLocation(e.target.value)}
                    placeholder="Rack A-2"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Collection Notes
                </label>
                <textarea
                  rows={2}
                  value={createNotes}
                  onChange={(e) => setCreateNotes(e.target.value)}
                  placeholder="Optional fasting / site / handling notes"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createSubmitting}
                  className="rounded-lg bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  {createSubmitting ? "Saving..." : "Register Sample"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Sample Detail & Chain-of-Custody Drawer */}
      {(detail || detailLoading) && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/50">
          <div className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2 className="text-lg font-bold text-navy-900">Sample Tracking Detail</h2>
                {detail && (
                  <div className="font-mono text-xs font-semibold text-teal-700">
                    {detail.sample_code}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => setDetail(null)}
                className="rounded-lg p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {detailLoading || !detail ? (
              <div className="flex flex-1 items-center justify-center gap-2 text-sm text-slate-500">
                <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
                Loading sample timeline...
              </div>
            ) : (
              <div className="flex-1 space-y-5 overflow-y-auto p-5">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Barcode-Ready Sample ID
                    </span>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => void copyCode(detail.sample_code)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Copy className="h-3 w-3" />
                        Copy
                      </button>
                      <button
                        type="button"
                        onClick={() => printLabel(detail)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Printer className="h-3 w-3" />
                        Print Label
                      </button>
                    </div>
                  </div>
                  <div className="mt-2 font-mono text-2xl font-bold tracking-widest text-navy-900">
                    {detail.sample_code}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_META[detail.status].badge}`}
                    >
                      {STATUS_META[detail.status].label}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase ${PRIORITY_BADGE[detail.priority]}`}
                    >
                      {detail.priority}
                    </span>
                    {detail.is_delayed && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
                        <AlertTriangle className="h-3 w-3" />
                        Delayed Alert
                      </span>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <div className="text-xs text-slate-500">Patient</div>
                    <div className="font-semibold text-navy-900">{detail.patient_name}</div>
                    <div className="text-xs text-slate-500">{detail.patient_code}</div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Order / Report</div>
                    <div className="font-semibold text-navy-900">{detail.order_code}</div>
                    <div className="text-xs text-slate-500">
                      {detail.report_code ?? "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Specimen</div>
                    <div className="font-medium text-slate-800">{detail.specimen_type}</div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Container</div>
                    <div className="font-medium text-slate-800">
                      {detail.container_type ?? "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Volume</div>
                    <div className="font-medium text-slate-800">
                      {detail.volume_ml != null ? `${detail.volume_ml} mL` : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-slate-500">Storage Location</div>
                    <div className="font-medium text-slate-800">
                      {detail.storage_location ?? "—"}
                    </div>
                  </div>
                </div>

                {detail.linked_tests.length > 0 && (
                  <div>
                    <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Linked Tests
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {detail.linked_tests.map((t) => (
                        <span
                          key={t.order_item_id}
                          className="rounded-md border border-teal-200 bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800"
                        >
                          {t.test_code} · {t.test_name}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {detail.rejection_reason && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
                    <div className="text-xs font-semibold uppercase">Rejection Reason</div>
                    <div className="mt-1">{detail.rejection_reason}</div>
                  </div>
                )}

                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Chain-of-Custody Timeline
                  </div>
                  <div className="space-y-3 border-l-2 border-slate-200 pl-4">
                    {detail.events.map((ev) => (
                      <div key={ev.id} className="relative text-xs">
                        <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-teal-600" />
                        <div className="font-semibold text-navy-900">
                          {ev.from_status
                            ? `${ev.from_status} → ${ev.to_status}`
                            : ev.to_status}
                        </div>
                        <div className="text-slate-500">
                          {ev.staff_name} ({ev.staff_role}) ·{" "}
                          {formatDateTime(ev.created_at)}
                        </div>
                        {ev.notes && (
                          <div className="mt-0.5 text-slate-700">{ev.notes}</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </Layout>
  );
}
