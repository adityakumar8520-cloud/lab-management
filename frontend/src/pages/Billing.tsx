// Billing & Payment Management: supports Today's Revenue & Pending Payments dashboard filters.

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import type { OrderReportRow } from "../types";

export default function Billing() {
  const { user } = useAuth();
  const canCollect = user?.role === "administrator" || user?.role === "receptionist";
  const [searchParams, setSearchParams] = useSearchParams();

  const filterMode = searchParams.get("filter") ?? "all";
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<OrderReportRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [payOrder, setPayOrder] = useState<OrderReportRow | null>(null);
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState<"Cash" | "UPI" | "Card" | "Bank Transfer">("UPI");
  const [payRef, setPayRef] = useState("");
  const [saving, setSaving] = useState(false);

  const loadBilling = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const apiFilter =
        filterMode === "today"
          ? "today"
          : filterMode === "pending"
            ? "pending_payment"
            : undefined;
      const res = await api.listOrders({
        q: query.trim() || undefined,
        filter: apiFilter,
      });
      setRows(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load billing records.");
    } finally {
      setLoading(false);
    }
  }, [filterMode, query]);

  useEffect(() => {
    const t = setTimeout(() => void loadBilling(), 180);
    return () => clearTimeout(t);
  }, [loadBilling]);

  const totals = useMemo(() => {
    return rows.reduce(
      (acc, r) => ({
        billed: acc.billed + r.total_amount,
        paid: acc.paid + r.paid_amount,
        balance: acc.balance + r.balance_amount,
      }),
      { billed: 0, paid: 0, balance: 0 }
    );
  }, [rows]);

  const openPaymentModal = (order: OrderReportRow) => {
    setPayOrder(order);
    setPayAmount(order.balance_amount.toFixed(2));
    setPayRef("");
    setError(null);
  };

  const handleRecordPayment = async (e: FormEvent) => {
    e.preventDefault();
    if (!payOrder) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await api.recordOrderPayment(payOrder.id, {
        amount: Number(payAmount),
        payment_method: payMethod,
        reference_no: payRef.trim() || null,
      });
      setPayOrder(null);
      setMessage(
        `Payment recorded for ${updated.order_code}. Status: ${updated.payment_status.toUpperCase()}.`
      );
      await loadBilling();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Payment failed.");
    } finally {
      setSaving(false);
    }
  };

  const pageTitle =
    filterMode === "today"
      ? "Billing — Today's Summary"
      : filterMode === "pending"
        ? "Billing — Pending Payments"
        : "Billing & Invoices";

  return (
    <Layout
      title={pageTitle}
      subtitle="Track order charges, collect payments, and reconcile outstanding balances."
      actions={
        <div className="flex items-center gap-2">
          {filterMode !== "all" && (
            <button
              type="button"
              onClick={() => setSearchParams({}, { replace: true })}
              className="rounded-md border border-teal-300 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-900 hover:bg-teal-100"
            >
              Remove Filter (Show All)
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
      {/* Summary Strip */}
      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-semibold uppercase text-slate-500">Total Billed</div>
          <div className="mt-1 text-2xl font-bold text-navy-900">
            INR {totals.billed.toFixed(2)}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-semibold uppercase text-slate-500">Collected</div>
          <div className="mt-1 text-2xl font-bold text-emerald-700">
            INR {totals.paid.toFixed(2)}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-semibold uppercase text-slate-500">Outstanding Balance</div>
          <div className="mt-1 text-2xl font-bold text-amber-700">
            INR {totals.balance.toFixed(2)}
          </div>
        </div>
      </div>

      {/* Filter Tabs + Search */}
      <div className="mb-5 space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap gap-2">
          {[
            { id: "all", label: "All Invoices" },
            { id: "today", label: "Today's Billing" },
            { id: "pending", label: "Pending Payments" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() =>
                tab.id === "all"
                  ? setSearchParams({}, { replace: true })
                  : setSearchParams({ filter: tab.id }, { replace: true })
              }
              className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                filterMode === tab.id
                  ? "bg-navy-900 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by Order ID, Report ID, Patient ID, name, or phone..."
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-teal-600 focus:outline-none"
        />
      </div>

      {message && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          {message}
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
                <th className="px-4 py-3">Order / Report ID</th>
                <th className="px-4 py-3">Patient</th>
                <th className="px-4 py-3">Tests</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3 text-right">Paid</th>
                <th className="px-4 py-3 text-right">Balance</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    Loading invoices...
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    {filterMode === "pending"
                      ? "No unpaid invoices pending."
                      : "No billing records matched your filter."}
                  </td>
                </tr>
              ) : (
                rows.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs font-bold text-navy-900">
                        {order.order_code}
                      </div>
                      <div className="font-mono text-[11px] text-slate-500">
                        {order.report_code ?? "—"}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{order.patient_name}</div>
                      <div className="text-xs text-slate-500">{order.patient_code}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {order.test_names.length > 0 ? order.test_names.join(", ") : "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-medium">
                      INR {order.total_amount.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right text-emerald-700">
                      INR {order.paid_amount.toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-amber-800">
                      INR {order.balance_amount.toFixed(2)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                          order.payment_status === "paid"
                            ? "bg-emerald-50 text-emerald-700"
                            : order.payment_status === "partial"
                              ? "bg-amber-50 text-amber-700"
                              : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {order.payment_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canCollect && order.balance_amount > 0 ? (
                        <button
                          type="button"
                          onClick={() => openPaymentModal(order)}
                          className="rounded bg-teal-600 px-3 py-1 text-xs font-semibold text-white hover:bg-teal-700"
                        >
                          Collect Payment
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">
                          {order.balance_amount === 0 ? "Settled" : "View Only"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Collect Payment Modal */}
      {payOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-navy-900">
              Collect Payment — {payOrder.order_code}
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              {payOrder.patient_name} · Remaining Balance: INR {payOrder.balance_amount.toFixed(2)}
            </p>
            <form onSubmit={(e) => void handleRecordPayment(e)} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Amount (INR) *
                </label>
                <input
                  type="number"
                  step="0.01"
                  min={0.01}
                  max={payOrder.balance_amount}
                  required
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Payment Method
                </label>
                <select
                  value={payMethod}
                  onChange={(e) =>
                    setPayMethod(e.target.value as "Cash" | "UPI" | "Card" | "Bank Transfer")
                  }
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="UPI">UPI</option>
                  <option value="Cash">Cash</option>
                  <option value="Card">Card</option>
                  <option value="Bank Transfer">Bank Transfer</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Reference / Transaction ID (Optional)
                </label>
                <input
                  type="text"
                  value={payRef}
                  onChange={(e) => setPayRef(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setPayOrder(null)}
                  className="rounded-md border border-slate-300 px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
                >
                  {saving ? "Recording..." : "Confirm Payment"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </Layout>
  );
}
