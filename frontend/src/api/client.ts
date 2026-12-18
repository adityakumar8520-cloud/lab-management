// All communication with the backend lives in this one file.
// Pages never call fetch() directly; they call functions from `api`.

import type { DashboardStats } from "../types";

const BASE_URL = "/api"; // forwarded to FastAPI by the Vite proxy (see vite.config.ts)

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`);
  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  getDashboardStats: () => request<DashboardStats>("/dashboard/stats"),
};
