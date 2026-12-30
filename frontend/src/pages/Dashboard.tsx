// Interactive live database-driven LIMS Dashboard.

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";
import StatCard from "../components/StatCard";
import type { DashboardOverview, OperationalAlert } from "../types";

const ALERT_STYLES: Record<OperationalAlert["severity"], string> = {
  urgent: "border-red-300 bg-red-50 text-red-950 hover:border-red-400 hover:bg-red-100/70",
  warning:
    "border-amber-300 bg-amber-50 text-amber-950 hover:border-amber-400 hover:bg-amber-100/70",
  info: "border-teal-300 bg-teal-50 text-teal-950 hover:border-teal-400 hover:bg-teal-100/70",
};

const ORDER_STATUS_STYLES: Record<string, string> = {
  booked: "bg-sky-50 text-sky-800 border-sky-200",
  draft: "bg-amber-50 text-amber-800 border-amber-200",
  reviewed: "bg-indigo-50 text-indigo-800 border-indigo-200",
  approved: "bg-emerald-50 text-emerald-800 border-emerald-200",
};

function getAlertTarget(alert: OperationalAlert): string {
  const title = alert.title.toLowerCase();
  if (title.includes("24 hours") || alert.severity === "urgent") {
    return "/reports?filter=overdue";
  }
  if (title.includes("approval")) {
    return "/reports?status=reviewed";
  }
  if (title.includes("processing") || title.includes("booked")) {
    return "/reports?status=booked";
  }
  return "/reports";
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatInr(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}

export default function Dashboard() {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const overview = await api.getDashboardOverview();
      setData(overview);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not load dashboard data. Is the backend running on port 8000?"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const maxDailyCount = data
    ? Math.max(
        1,
        ...data.daily_registrations.map((d) => Math.max(d.registrations, d.visits))
      )
    : 1;

  return (
    <Layout
      title="Laboratory Dashboard"
      subtitle="Click any metric or operational alert to inspect matching records."
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadDashboard()}
            disabled={loading}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
          <Link
            to="/registration"
            className="rounded-md bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700"
          >
            Register Patient
          </Link>
        </div>
      }
    >
      {error && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {!data && loading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          Loading live laboratory statistics...
        </div>
      ) : data ? (
        <div className="space-y-6">
          {/* Clickable KPI Grid */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            <StatCard
              label="Total Patients"
              value={data.stats.total_patients}
              hint="Open patient directory"
              to="/patients"
              tone="navy"
            />
            <StatCard
              label="Today's Registrations"
              value={data.stats.todays_registrations}
              hint={`${data.stats.todays_visits} visit(s) today`}
              to="/patients?today=true"
              tone="teal"
            />
            <StatCard
              label="Total Tests Booked"
              value={data.stats.total_orders_booked}
              hint="View all test orders"
              to="/reports"
              tone="navy"
            />
            <StatCard
              label="Awaiting Processing"
              value={data.stats.samples_awaiting_processing}
              hint="Orders in booked status"
              to="/reports?status=booked"
              tone="amber"
            />
            <StatCard
              label="Results to Review"
              value={data.stats.results_awaiting_review}
              hint="Orders in draft status"
              to="/reports?status=draft"
              tone="amber"
            />
            <StatCard
              label="Awaiting Approval"
              value={data.stats.reports_awaiting_approval}
              hint="Pending pathologist sign-off"
              to="/reports?status=reviewed"
              tone="navy"
            />
            <StatCard
              label="Completed Reports"
              value={data.stats.completed_reports}
              hint="Approved reports"
              to="/reports?status=approved"
              tone="emerald"
            />
            <StatCard
              label="Today's Revenue"
              value={formatInr(data.stats.todays_revenue)}
              hint="View today's billing"
              to="/billing?filter=today"
              tone="teal"
            />
            <StatCard
              label="Pending Payments"
              value={formatInr(data.stats.pending_payments)}
              hint="View unpaid invoices"
              to="/billing?filter=pending"
              tone="slate"
            />
            <StatCard
              label="Test Catalogue"
              value={data.stats.total_tests}
              hint="Open Test Management"
              to="/tests"
              tone="teal"
            />
          </div>

          {/* Clickable Operational Alerts */}
          <div className="grid gap-3 md:grid-cols-3">
            {data.alerts.map((alert, idx) => (
              <Link
                key={`${alert.title}-${idx}`}
                to={getAlertTarget(alert)}
                className={`block cursor-pointer rounded-lg border p-4 transition-colors ${ALERT_STYLES[alert.severity]}`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-bold">{alert.title}</div>
                  <span className="text-xs font-semibold underline">Open</span>
                </div>
                <div className="mt-1 text-xs opacity-90">{alert.detail}</div>
              </Link>
            ))}
          </div>

          {/* Daily Registration Chart + Department Summary */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-navy-900">
                    Daily Registrations &amp; Visits (Last 7 Days)
                  </h2>
                  <p className="text-xs text-slate-500">
                    New registrations (teal) vs total visits (navy)
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-7 items-end gap-3 pt-4">
                {data.daily_registrations.map((point) => {
                  const regHeight = Math.round((point.registrations / maxDailyCount) * 120);
                  const visitHeight = Math.round((point.visits / maxDailyCount) * 120);
                  return (
                    <div key={point.date} className="flex flex-col items-center gap-2">
                      <div className="flex h-32 items-end gap-1.5">
                        <div
                          title={`${point.registrations} registration(s)`}
                          style={{ height: `${Math.max(4, regHeight)}px` }}
                          className="w-4 rounded-t bg-teal-500"
                        />
                        <div
                          title={`${point.visits} visit(s)`}
                          style={{ height: `${Math.max(4, visitHeight)}px` }}
                          className="w-4 rounded-t bg-navy-800"
                        />
                      </div>
                      <div className="text-center">
                        <div className="text-[11px] font-semibold text-slate-700">
                          {point.registrations}/{point.visits}
                        </div>
                        <div className="text-[10px] text-slate-500">{point.label}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-navy-900">Catalogue &amp; Stages</h2>
                  <p className="text-xs text-slate-500">Click any row to filter</p>
                </div>
                <Link to="/tests" className="text-xs font-semibold text-teal-700 hover:underline">
                  Manage
                </Link>
              </div>
              <div className="mt-4 space-y-2">
                {data.test_statistics.map((item) => (
                  <Link
                    key={item.category}
                    to={`/tests?department=${encodeURIComponent(item.category)}`}
                    className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2 text-xs hover:bg-teal-50"
                  >
                    <span className="font-semibold text-slate-800">{item.category}</span>
                    <span className="rounded bg-navy-900/10 px-2 py-0.5 font-bold text-navy-900">
                      {item.test_count}
                    </span>
                  </Link>
                ))}
              </div>

              <div className="mt-4 border-t border-slate-200 pt-4">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Orders by Stage
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {data.order_status_breakdown.map((row) => (
                    <Link
                      key={row.status}
                      to={`/reports?status=${row.status}`}
                      className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-1.5 text-xs hover:border-teal-400 hover:bg-slate-50"
                    >
                      <span className="capitalize text-slate-700">{row.status}</span>
                      <span className="font-bold text-navy-900">{row.count}</span>
                    </Link>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Recent Registrations, Recent Orders, and Pending Work List */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <h2 className="text-sm font-bold text-navy-900">Recent Registrations</h2>
                <Link
                  to="/patients"
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  View all
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {data.recent_registrations.length === 0 ? (
                  <div className="p-5 text-sm text-slate-500">No patients registered yet.</div>
                ) : (
                  data.recent_registrations.map((patient) => (
                    <Link
                      key={patient.id}
                      to={`/patients?selected=${patient.id}`}
                      className="flex items-center justify-between px-5 py-3 text-sm hover:bg-slate-50"
                    >
                      <div>
                        <div className="font-medium text-slate-900">{patient.full_name}</div>
                        <div className="text-xs text-slate-500">
                          <span className="font-mono">{patient.patient_code}</span> ·{" "}
                          {patient.phone}
                        </div>
                      </div>
                      <div className="text-right text-xs text-slate-500">
                        <div>{patient.visit_count} visit(s)</div>
                        <div>{formatDateTime(patient.created_at)}</div>
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <h2 className="text-sm font-bold text-navy-900">Recent Test Orders</h2>
                <Link
                  to="/reports"
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  View all
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {data.recent_orders.length === 0 ? (
                  <div className="p-5 text-sm text-slate-500">No orders booked yet.</div>
                ) : (
                  data.recent_orders.map((order) => (
                    <Link
                      key={order.id}
                      to={`/reports?q=${order.order_code}`}
                      className="flex items-center justify-between px-5 py-3 text-sm hover:bg-slate-50"
                    >
                      <div>
                        <div className="font-medium text-slate-900">{order.patient_name}</div>
                        <div className="text-xs text-slate-500">
                          <span className="font-mono">{order.order_code}</span> ·{" "}
                          {order.patient_code}
                        </div>
                      </div>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                          ORDER_STATUS_STYLES[order.status] ??
                          "border-slate-200 bg-slate-100 text-slate-700"
                        }`}
                      >
                        {order.status}
                      </span>
                    </Link>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
                <h2 className="text-sm font-bold text-navy-900">Pending Work List</h2>
                <Link
                  to="/reports?status=reviewed"
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  Approval Queue
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {data.pending_work.length === 0 ? (
                  <div className="p-5 text-sm text-slate-500">
                    All orders have been approved.
                  </div>
                ) : (
                  data.pending_work.map((item) => (
                    <Link
                      key={item.id}
                      to={`/reports?q=${item.order_code}`}
                      className="flex items-center justify-between px-5 py-3 text-sm hover:bg-slate-50"
                    >
                      <div>
                        <div className="font-mono text-xs font-semibold text-navy-900">
                          {item.order_code}
                        </div>
                        <div className="text-xs text-slate-600">{item.patient_name}</div>
                      </div>
                      <div className="text-right">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold capitalize ${
                            ORDER_STATUS_STYLES[item.status] ??
                            "border-slate-200 bg-slate-100 text-slate-700"
                          }`}
                        >
                          {item.status}
                        </span>
                        <div className="mt-0.5 text-[11px] text-slate-400">
                          {formatDateTime(item.created_at)}
                        </div>
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </Layout>
  );
}
