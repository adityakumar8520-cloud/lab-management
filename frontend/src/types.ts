// TypeScript shapes of the data the backend sends us.
// Keep these in sync with backend/app/schemas.py.

export interface DashboardStats {
  total_patients: number;
  todays_patients: number;
  total_tests: number;
  pending_reports: number;
}
