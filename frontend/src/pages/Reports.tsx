// Orders & Reports Queue: supports Dashboard status/overdue filters, Review, and Authorized Approval.

import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type { OrderReportRow } from "../types";

const STATUS_META: Record<
  string,
  { label: string; pageTitle: string; emptyText: string; badge: string }
> = {
  booked: {
    label: "Awaiting Processing",
    pageTitle: "Reports & Orders — Awaiting Processing",
    emptyText: "No orders awaiting sample processing.",
    badge: "border-sky-200 bg-sky-50 text-sky-800",
  },
  draft: {
    label: "Results to Review",
    pageTitle: "Reports & Orders — Results to Review",
    emptyText: "No draft results waiting for review.",
    badge: "border-amber-200 bg-amber-50 text-amber-800",
  },
  reviewed: {
    label: "Awaiting Approval",
    pageTitle: "Reports — Awaiting Approval",
    emptyText: "No reports awaiting approval",
    badge: "border-indigo-200 bg-indigo-50 text-indigo-800",
  },
  approved: {
    label: "Completed / Approved",
    pageTitle: "Reports — Completed & Approved",
    emptyText: "No approved reports found.",
    badge: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  report_generated: {
    label: "Report Generated",
    pageTitle: "Reports — Generated PDF Reports",
    emptyText: "No generated reports found.",
    badge: "border-teal-200 bg-teal-50 text-teal-800",
  },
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

export default function Reports() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const statusParam = searchParams.get("status") ?? "all";
  const filterParam = searchParams.get("filter") ?? "";
  const initialQuery = searchParams.get("q") ?? "";

  const [query, setQuery] = useState(initialQuery);
  const [rows, setRows] = useState<OrderReportRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [selectedOrder, setSelectedOrder] = useState<OrderReportRow | null>(null);

  useEffect(() => {
    setQuery(searchParams.get("q") ?? "");
  }, [searchParams]);

  const canReview =
    user?.role === "administrator" ||
    user?.role === "technician" ||
    user?.role === "approver";
  const canApprove = user?.role === "administrator" || user?.role === "approver";

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listOrders({
        q: query.trim() || undefined,
        status: statusParam !== "all" ? statusParam : undefined,
        filter: filterParam || undefined,
      });
      setRows(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load orders/reports.");
    } finally {
      setLoading(false);
    }
  }, [query, statusParam, filterParam]);

  useEffect(() => {
    const t = setTimeout(() => void loadOrders(), 180);
    return () => clearTimeout(t);
  }, [loadOrders]);

  const applyStatus = (nextStatus: string) => {
    const next = new URLSearchParams();
    if (nextStatus !== "all") next.set("status", nextStatus);
    if (query.trim()) next.set("q", query.trim());
    setSearchParams(next, { replace: true });
  };

  const clearAllFilters = () => {
    setQuery("");
    setSearchParams({}, { replace: true });
  };

  const handleStatusChange = async (
    order: OrderReportRow,
    nextStatus: "draft" | "reviewed" | "approved"
  ) => {
    setError(null);
    setActionMessage(null);
    try {
      const updated = await api.updateOrderStatus(order.id, nextStatus);
      setActionMessage(
        `${updated.report_code ?? updated.order_code} updated to ${
          STATUS_META[nextStatus]?.label ?? nextStatus
        }.`
      );
      if (selectedOrder?.id === updated.id) {
        setSelectedOrder(updated);
      }
      await loadOrders();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update report status.");
    }
  };

  const isFiltered = statusParam !== "all" || Boolean(filterParam) || Boolean(query.trim());
  const pageTitle =
    filterParam === "overdue"
      ? "Reports & Orders — Overdue (> 24 Hours)"
      : STATUS_META[statusParam]?.pageTitle ?? "Reports & Test Orders";

  const emptyMessage =
    filterParam === "overdue"
      ? "No overdue orders found."
      : STATUS_META[statusParam]?.emptyText ?? "No orders or reports matched your criteria.";

  return (
    <Layout
      title={pageTitle}
      subtitle="Review booked orders, result entry readiness, and authorized report approvals."
      actions={
        <div className="flex items-center gap-2">
          {isFiltered && (
            <button
              type="button"
              onClick={clearAllFilters}
              className="rounded-md border border-teal-300 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100"
            >
              Remove Filters (Show All)
            </button>
          )}
          <Link
            to="/"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Dashboard
          </Link>
        </div>
      }
    >
      {/* Quick Status Tabs & Search */}
      <div className="mb-5 space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap gap-2">
          {[
            { id: "all", label: "All Orders" },
            { id: "booked", label: "Awaiting Processing" },
            { id: "draft", label: "Results to Review" },
            { id: "reviewed", label: "Awaiting Approval" },
            { id: "approved", label: "Completed Reports" },
          ].map((tab) => {
            const active = statusParam === tab.id && !filterParam;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => applyStatus(tab.id)}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                  active
                    ? "bg-navy-900 text-white"
                    : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
          {filterParam === "overdue" && (
            <span className="rounded-md bg-red-100 px-3 py-1.5 text-xs font-semibold text-red-800">
              Overdue &gt; 24 Hours
            </span>
          )}
        </div>

        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by Report ID (LP-R-...), Order ID, Patient ID, name, or phone..."
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
        />
      </div>

      {actionMessage && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {actionMessage}
        </div>
      )}
      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-4 py-3">Report ID</th>
                <th className="px-4 py-3">Patient ID</th>
                <th className="px-4 py-3">Patient Name</th>
                <th className="px-4 py-3">Test Name</th>
                <th className="px-4 py-3">Referring Doctor</th>
                <th className="px-4 py-3">Result Entry Date</th>
                <th className="px-4 py-3">Current Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    Loading reports...
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center font-medium text-slate-600">
                    {emptyMessage}
                  </td>
                </tr>
              ) : (
                rows.map((row) => {
                  const meta = STATUS_META[row.status];
                  return (
                    <tr key={row.id} className="hover:bg-slate-50">
                      <td className="whitespace-nowrap px-4 py-3">
                        <div className="font-mono text-xs font-bold text-navy-900">
                          {row.report_code ?? row.order_code}
                        </div>
                        <div className="font-mono text-[11px] text-slate-500">
                          {row.order_code}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-700">
                        {row.patient_code}
                      </td>
                      <td className="px-4 py-3 font-medium text-slate-900">
                        <Link
                          to={`/patients?selected=${row.patient_id}`}
                          className="hover:text-teal-700 hover:underline"
                        >
                          {row.patient_name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-700">
                        {row.test_names.length > 0
                          ? row.test_names.join(", ")
                          : "Legacy order (no itemized tests)"}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-700">
                        {row.referring_doctor}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                        {formatDateTime(row.result_entered_at ?? row.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                            meta?.badge ?? "border-slate-200 bg-slate-100 text-slate-700"
                          }`}
                        >
                          {meta?.label ?? row.status}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Link
                            to={`/results?order=${row.id}`}
                            className="rounded border border-teal-300 bg-teal-50 px-2.5 py-1 text-xs font-semibold text-teal-800 hover:bg-teal-100"
                          >
                            Results
                          </Link>
                          <button
                            type="button"
                            onClick={() =>
                              void api.downloadOrderPdf(
                                row.id,
                                `${row.report_code ?? row.order_code}.pdf`
                              )
                            }
                            className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            PDF
                          </button>
                          <button
                            type="button"
                            onClick={() => setSelectedOrder(row)}
                            className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                          >
                            Summary
                          </button>
                          {canReview &&
                            (row.status === "booked" || row.status === "draft") && (
                              <button
                                type="button"
                                onClick={() => void handleStatusChange(row, "reviewed")}
                                className="rounded border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
                              >
                                Review
                              </button>
                            )}
                          {canApprove && row.status === "reviewed" && (
                            <button
                              type="button"
                              onClick={() => void handleStatusChange(row, "approved")}
                              className="rounded bg-teal-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-teal-700"
                            >
                              Approve
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* View Report Summary Modal */}
      {selectedOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
              <div>
                <div className="font-mono text-xs font-semibold text-teal-700">
                  {selectedOrder.report_code ?? selectedOrder.order_code}
                </div>
                <h2 className="text-lg font-bold text-navy-900">
                  Order &amp; Report Summary — {selectedOrder.patient_name}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedOrder(null)}
                className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Close
              </button>
            </div>

            <div className="space-y-4 p-6 text-sm">
              <div className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-3">
                <div>
                  <div className="text-slate-500">Patient ID</div>
                  <div className="font-mono font-bold text-navy-900">
                    {selectedOrder.patient_code}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Visit ID</div>
                  <div className="font-mono font-bold text-navy-900">
                    {selectedOrder.visit_code ?? "—"}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Referring Doctor</div>
                  <div className="font-semibold text-slate-900">
                    {selectedOrder.referring_doctor}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Booked On</div>
                  <div>{formatDateTime(selectedOrder.created_at)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Reviewed On</div>
                  <div>{formatDateTime(selectedOrder.reviewed_at)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Approved On</div>
                  <div>{formatDateTime(selectedOrder.approved_at)}</div>
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-navy-900">
                  Booked Laboratory Tests
                </h3>
                {selectedOrder.items.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No itemized tests recorded (legacy prototype order).
                  </p>
                ) : (
                  <table className="min-w-full divide-y divide-slate-200 rounded-lg border border-slate-200 text-xs">
                    <thead className="bg-slate-50 font-semibold text-slate-600">
                      <tr>
                        <th className="px-3 py-2 text-left">Code</th>
                        <th className="px-3 py-2 text-left">Test Name</th>
                        <th className="px-3 py-2 text-left">Department</th>
                        <th className="px-3 py-2 text-right">Price</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {selectedOrder.items.map((item) => (
                        <tr key={item.id}>
                          <td className="px-3 py-2 font-mono font-semibold">
                            {item.test_code_snapshot}
                          </td>
                          <td className="px-3 py-2 font-medium">{item.test_name_snapshot}</td>
                          <td className="px-3 py-2 text-slate-600">
                            {item.department_snapshot}
                          </td>
                          <td className="px-3 py-2 text-right">
                            INR {item.price_snapshot.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-4">
                <div className="text-xs text-slate-600">
                  Status:{" "}
                  <span className="font-semibold">
                    {STATUS_META[selectedOrder.status]?.label ?? selectedOrder.status}
                  </span>
                </div>
                <div className="flex gap-2">
                  {canReview &&
                    (selectedOrder.status === "booked" ||
                      selectedOrder.status === "draft") && (
                      <button
                        type="button"
                        onClick={() => void handleStatusChange(selectedOrder, "reviewed")}
                        className="rounded-md bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                      >
                        Submit for Approval (Review)
                      </button>
                    )}
                  {canApprove && selectedOrder.status === "reviewed" && (
                    <button
                      type="button"
                      onClick={() => void handleStatusChange(selectedOrder, "approved")}
                      className="rounded-md bg-teal-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
                    >
                      Approve Report
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
