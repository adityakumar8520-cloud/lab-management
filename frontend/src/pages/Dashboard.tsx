// The dashboard page: loads the four summary numbers and shows them as cards.

import { useEffect, useState } from "react";
import { api } from "../api/client";
import StatCard from "../components/StatCard";
import type { DashboardStats } from "../types";

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Runs once when the page first appears.
  useEffect(() => {
    api
      .getDashboardStats()
      .then(setStats)
      .catch(() =>
        setError("Could not load dashboard data. Is the backend running on port 8000?")
      );
  }, []);

  if (error) return <div className="message error">{error}</div>;
  if (!stats) return <div className="message">Loading...</div>;

  return (
    <div className="stat-grid">
      <StatCard label="Total Patients" value={stats.total_patients} />
      <StatCard label="Today's Patients" value={stats.todays_patients} />
      <StatCard label="Total Tests" value={stats.total_tests} hint="In the test catalogue" />
      <StatCard label="Pending Reports" value={stats.pending_reports} hint="Not yet approved" />
    </div>
  );
}
