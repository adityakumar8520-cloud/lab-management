// All communication with the FastAPI backend lives here.

import type {
  AuditLogItem,
  BackupFileItem,
  BackupResponse,
  DashboardOverview,
  DashboardStats,
  Doctor,
  LabSetting,
  LabSettingPublic,
  LabSettingUpdatePayload,
  LoginResponse,
  OrderListResponse,
  OrderReportRow,
  PatientCreatePayload,
  PatientDetail,
  PatientDuplicateCheckResponse,
  PatientDuplicateMatch,
  PatientListResponse,
  PatientUpdatePayload,
  PatientVisit,
  PatientVisitCreatePayload,
  PaymentRecord,
  ReferenceInterval,
  ResultOrderSheet,
  ResultQueueResponse,
  ResultType,
  ResultValueInput,
  SampleDetail,
  SampleGenerateResult,
  SampleListResponse,
  SampleOrderCandidate,
  SamplePriority,
  SampleStatus,
  StaffCreatePayload,
  StaffUpdatePayload,
  StaffUser,
  TestDetail,
  TestItem,
  TestParameter,
} from "../types";

const BASE_URL = "/api";
const TOKEN_STORAGE_KEY = "labpulse_auth_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  matches?: PatientDuplicateMatch[];

  constructor(message: string, status: number, matches?: PatientDuplicateMatch[]) {
    super(message);
    this.status = status;
    this.matches = matches;
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options?.headers ?? {}),
    },
    ...options,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    let matches: PatientDuplicateMatch[] | undefined;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") {
        message = body.detail;
      } else if (body?.detail?.message) {
        message = body.detail.message;
        matches = body.detail.matches;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
    } catch {
      // Keep default status message when body is not JSON
    }
    if (response.status === 401 && path !== "/auth/login") {
      window.dispatchEvent(new CustomEvent("labpulse:unauthorized"));
    }
    throw new ApiError(message, response.status, matches);
  }

  return response.json() as Promise<T>;
}

export const api = {
  // Auth
  login: (username: string, password: string) =>
    request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  getMe: () => request<StaffUser>("/auth/me"),

  // Dashboard
  getDashboardStats: () => request<DashboardStats>("/dashboard/stats"),
  getDashboardOverview: () => request<DashboardOverview>("/dashboard/overview"),

  // Patients & Visits
  listPatients: (params?: {
    q?: string;
    gender?: string;
    registered_today?: boolean;
    limit?: number;
    offset?: number;
  }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.gender && params.gender !== "All") search.set("gender", params.gender);
    if (params?.registered_today) search.set("registered_today", "true");
    if (params?.limit) search.set("limit", String(params.limit));
    if (params?.offset) search.set("offset", String(params.offset));
    const qs = search.toString();
    return request<PatientListResponse>(`/patients${qs ? `?${qs}` : ""}`);
  },

  checkDuplicatePatient: (payload: {
    full_name: string;
    phone: string;
    date_of_birth?: string | null;
    gender?: string;
  }) =>
    request<PatientDuplicateCheckResponse>("/patients/check-duplicate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  registerPatient: (payload: PatientCreatePayload) =>
    request<PatientDetail>("/patients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPatient: (id: number) => request<PatientDetail>(`/patients/${id}`),

  updatePatient: (id: number, payload: PatientUpdatePayload) =>
    request<PatientDetail>(`/patients/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deletePatient: (id: number) =>
    request<{ ok: boolean; deleted_patient_code: string; deleted_orders: number }>(
      `/patients/${id}`,
      { method: "DELETE" }
    ),

  createPatientVisit: (patientId: number, payload: PatientVisitCreatePayload) =>
    request<PatientVisit>(`/patients/${patientId}/visits`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Doctors
  listDoctors: (params?: { q?: string; active_only?: boolean }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.active_only) search.set("active_only", "true");
    const qs = search.toString();
    return request<Doctor[]>(`/doctors${qs ? `?${qs}` : ""}`);
  },
  createDoctor: (payload: {
    full_name: string;
    specialization?: string | null;
    qualification?: string | null;
    clinic_name?: string | null;
    phone?: string | null;
    email?: string | null;
    address?: string | null;
  }) =>
    request<Doctor>("/doctors", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateDoctor: (
    id: number,
    payload: Partial<Omit<Doctor, "id" | "lab_id" | "doctor_code" | "created_at">>
  ) =>
    request<Doctor>(`/doctors/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Tests & Parameters
  listTests: (params?: { q?: string; department?: string; active_only?: boolean }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.department && params.department !== "ALL")
      search.set("department", params.department);
    if (params?.active_only) search.set("active_only", "true");
    const qs = search.toString();
    return request<TestItem[]>(`/tests${qs ? `?${qs}` : ""}`);
  },
  getTestDetail: (id: number) => request<TestDetail>(`/tests/${id}`),
  createTest: (payload: {
    code: string;
    name: string;
    department: string;
    price: number;
    specimen_type?: string | null;
    report_format?: string;
    display_order?: number;
  }) =>
    request<TestDetail>("/tests", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTest: (
    id: number,
    payload: Partial<{
      name: string;
      department: string;
      price: number;
      specimen_type: string | null;
      report_format: string;
      display_order: number;
      is_active: boolean;
    }>
  ) =>
    request<TestDetail>(`/tests/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addTestParameter: (
    testId: number,
    payload: {
      parameter_code: string;
      parameter_name: string;
      group_name?: string | null;
      display_order?: number;
      result_type: ResultType;
      unit?: string | null;
      specimen_type?: string | null;
      testing_method?: string | null;
      notes?: string | null;
    }
  ) =>
    request<TestParameter>(`/tests/${testId}/parameters`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateTestParameter: (
    parameterId: number,
    payload: Partial<{
      parameter_name: string;
      group_name: string | null;
      display_order: number;
      result_type: ResultType;
      unit: string | null;
      testing_method: string | null;
      notes: string | null;
      is_enabled: boolean;
    }>
  ) =>
    request<TestParameter>(`/tests/parameters/${parameterId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addReferenceInterval: (
    parameterId: number,
    payload: {
      gender: "Any" | "Male" | "Female";
      age_min_years?: number | null;
      age_max_years?: number | null;
      sample_type?: string | null;
      testing_method?: string | null;
      effective_date?: string | null;
      lower_limit?: number | null;
      upper_limit?: number | null;
      critical_low?: number | null;
      critical_high?: number | null;
      text_interval?: string | null;
      notes?: string | null;
    }
  ) =>
    request<ReferenceInterval>(`/tests/parameters/${parameterId}/intervals`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateReferenceInterval: (
    intervalId: number,
    payload: Partial<{
      gender: "Any" | "Male" | "Female";
      age_min_years: number | null;
      age_max_years: number | null;
      sample_type: string | null;
      testing_method: string | null;
      effective_date: string | null;
      lower_limit: number | null;
      upper_limit: number | null;
      critical_low: number | null;
      critical_high: number | null;
      text_interval: string | null;
      notes: string | null;
      is_active: boolean;
    }>
  ) =>
    request<ReferenceInterval>(`/tests/intervals/${intervalId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteReferenceInterval: (intervalId: number) =>
    fetch(`${BASE_URL}/tests/intervals/${intervalId}`, {
      method: "DELETE",
      headers: getStoredToken()
        ? { Authorization: `Bearer ${getStoredToken()}` }
        : {},
    }).then((res) => {
      if (!res.ok) throw new ApiError(`Failed to delete interval (${res.status})`, res.status);
    }),

  // Orders, Reports & Billing
  listOrders: (params?: { q?: string; status?: string; filter?: string }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.status && params.status !== "all") search.set("status", params.status);
    if (params?.filter) search.set("filter", params.filter);
    const qs = search.toString();
    return request<OrderListResponse>(`/orders${qs ? `?${qs}` : ""}`);
  },
  getOrder: (id: number) => request<OrderReportRow>(`/orders/${id}`),
  createOrder: (payload: {
    patient_id: number;
    visit_id: number;
    doctor_id?: number | null;
    test_ids: number[];
    discount_amount?: number;
  }) =>
    request<OrderReportRow>("/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateOrderStatus: (
    orderId: number,
    status: "booked" | "draft" | "reviewed" | "approved"
  ) =>
    request<OrderReportRow>(`/orders/${orderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  listOrderPayments: (orderId: number) =>
    request<PaymentRecord[]>(`/orders/${orderId}/payments`),
  recordOrderPayment: (
    orderId: number,
    payload: {
      amount: number;
      payment_method: "Cash" | "UPI" | "Card" | "Bank Transfer";
      reference_no?: string | null;
      notes?: string | null;
    }
  ) =>
    request<OrderReportRow>(`/orders/${orderId}/payments`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 2: Sample Management & Tracking
  listSamples: (params?: {
    q?: string;
    status?: string;
    priority?: string;
    delayed_only?: boolean;
  }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.status && params.status !== "all") search.set("status", params.status);
    if (params?.priority && params.priority !== "all") search.set("priority", params.priority);
    if (params?.delayed_only) search.set("delayed_only", "true");
    const qs = search.toString();
    return request<SampleListResponse>(`/samples${qs ? `?${qs}` : ""}`);
  },
  listPendingSampleOrders: () =>
    request<SampleOrderCandidate[]>("/samples/pending-orders"),
  getSampleDetail: (sampleId: number) =>
    request<SampleDetail>(`/samples/${sampleId}`),
  createSample: (payload: {
    order_id: number;
    specimen_type: string;
    container_type?: string | null;
    priority?: SamplePriority;
    volume_ml?: number | null;
    storage_location?: string | null;
    collection_notes?: string | null;
    order_item_ids?: number[];
  }) =>
    request<SampleDetail>("/samples", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  generateSamplesForOrder: (orderId: number) =>
    request<SampleGenerateResult>(`/samples/generate-for-order/${orderId}`, {
      method: "POST",
    }),
  syncPendingOrderSamples: () =>
    request<SampleGenerateResult>("/samples/sync-pending", {
      method: "POST",
    }),
  updateSampleStatus: (
    sampleId: number,
    payload: {
      status: SampleStatus;
      notes?: string | null;
      rejection_reason?: string | null;
      storage_location?: string | null;
      volume_ml?: number | null;
    }
  ) =>
    request<SampleDetail>(`/samples/${sampleId}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  recollectSample: (
    sampleId: number,
    payload?: {
      notes?: string | null;
      container_type?: string | null;
      priority?: SamplePriority;
    }
  ) =>
    request<SampleDetail>(`/samples/${sampleId}/recollect`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),

  // Phase 3: Result Entry & PDF Report Generation
  listResultQueue: (params?: { q?: string; status?: string }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.status && params.status !== "all") search.set("status", params.status);
    const qs = search.toString();
    return request<ResultQueueResponse>(`/results/queue${qs ? `?${qs}` : ""}`);
  },
  getResultOrderSheet: (orderId: number) =>
    request<ResultOrderSheet>(`/results/orders/${orderId}`),
  saveOrderResults: (
    orderId: number,
    payload: {
      values: ResultValueInput[];
      action: "draft" | "submit_for_approval";
      reason?: string;
    }
  ) =>
    request<ResultOrderSheet>(`/results/orders/${orderId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  approveOrderReport: (orderId: number, notes?: string) =>
    request<ResultOrderSheet>(`/results/orders/${orderId}/approve`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  downloadOrderPdf: async (orderId: number, fallbackFilename?: string) => {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/results/orders/${orderId}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError(`PDF download failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const disposition = res.headers.get("Content-Disposition");
    const match = disposition?.match(/filename="?([^"]+)"?/);
    a.download = match?.[1] ?? fallbackFilename ?? `lab_report_${orderId}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },
  downloadReportVersionPdf: async (reportId: number, filename: string) => {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/results/reports/${reportId}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError(`PDF download failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // Staff (Administrator only)
  listStaff: (params?: { q?: string; role?: string }) => {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.role && params.role !== "all") search.set("role", params.role);
    const qs = search.toString();
    return request<StaffUser[]>(`/staff${qs ? `?${qs}` : ""}`);
  },
  createStaff: (payload: StaffCreatePayload) =>
    request<StaffUser>("/staff", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateStaff: (id: number, payload: StaffUpdatePayload) =>
    request<StaffUser>(`/staff/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  resetStaffPassword: (id: number, new_password: string) =>
    request<{ message: string }>(`/staff/${id}/reset-password`, {
      method: "POST",
      body: JSON.stringify({ new_password }),
    }),

  // Settings, Backups & Audit Logs
  getPublicLabBranding: () => request<LabSettingPublic>("/settings/public"),
  getLabSettings: () => request<LabSetting>("/settings"),
  updateLabSettings: (payload: LabSettingUpdatePayload) =>
    request<LabSetting>("/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  previewBrandingReportPdf: async () => {
    const token = getStoredToken();
    const res = await fetch(`${BASE_URL}/settings/preview-report`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError(`Preview failed (${res.status})`, res.status);
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    window.open(url, "_blank");
    window.setTimeout(() => window.URL.revokeObjectURL(url), 60_000);
  },
  listBackups: () => request<BackupFileItem[]>("/settings/backups"),
  createBackup: () =>
    request<BackupResponse>("/settings/backup", { method: "POST" }),
  listAuditLogs: (limit = 50) =>
    request<AuditLogItem[]>(`/settings/audit-logs?limit=${limit}`),

  // Phase 4: Public QR Online Report Viewer
  getPublicReport: async (token: string) => {
    const res = await fetch(`${BASE_URL}/public/reports/${encodeURIComponent(token)}`);
    if (!res.ok) {
      throw new ApiError("Verified report not found for this QR code.", res.status);
    }
    return res.json() as Promise<import("../types").PublicReportView>;
  },
  getPublicReportPdfUrl: (token: string) =>
    `${BASE_URL}/public/reports/${encodeURIComponent(token)}/pdf`,

  // Phase 4: Direct Image-to-Result Upload & AI Double-Check Verification
  listOrderUploads: (orderId: number) =>
    request<import("../types").ReportSourceUpload[]>(`/results/orders/${orderId}/uploads`),
  uploadOrderSourceImage: async (orderId: number, file: File) => {
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("Could not read selected image file."));
      reader.readAsDataURL(file);
    });
    return request<import("../types").ReportSourceUpload>(
      `/results/orders/${orderId}/uploads`,
      {
        method: "POST",
        body: JSON.stringify({
          filename: file.name || "source_image.jpg",
          content_type: file.type || null,
          image_data_url: dataUrl,
        }),
      }
    );
  },
  verifyOrderUpload: (orderId: number, uploadId: number) =>
    request<import("../types").ReportSourceUpload>(
      `/results/orders/${orderId}/uploads/${uploadId}/verify`,
      { method: "POST" }
    ),
  confirmManualOrderUpload: (orderId: number, uploadId: number, notes?: string) =>
    request<import("../types").ReportSourceUpload>(
      `/results/orders/${orderId}/uploads/${uploadId}/confirm-manual`,
      { method: "POST", body: JSON.stringify({ notes: notes || null }) }
    ),

  // Phone QR Upload Sessions (Laptop -> Phone Camera)
  createPhoneUploadSession: (orderId: number) =>
    request<import("../types").PhoneUploadSession>(
      `/results/orders/${orderId}/phone-upload-session`,
      { method: "POST" }
    ),
  getPhoneUploadSessionStatus: (orderId: number, token: string) =>
    request<{
      token: string;
      status: "pending" | "uploaded" | "expired";
      upload_id: number | null;
      expires_at: string;
    }>(`/results/orders/${orderId}/phone-upload-session/${encodeURIComponent(token)}`),
  getPublicPhoneUploadInfo: async (token: string) => {
    const res = await fetch(`${BASE_URL}/public/uploads/${encodeURIComponent(token)}`);
    if (!res.ok) {
      throw new ApiError("Invalid or expired upload link.", res.status);
    }
    return res.json() as Promise<import("../types").PublicPhoneUploadInfo>;
  },
  submitPublicPhoneUpload: async (token: string, file: File) => {
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("Could not read selected image."));
      reader.readAsDataURL(file);
    });
    const res = await fetch(`${BASE_URL}/public/uploads/${encodeURIComponent(token)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: file.name || "phone_capture.jpg",
        content_type: file.type || null,
        image_data_url: dataUrl,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new ApiError(body.detail || `Upload failed (${res.status})`, res.status);
    }
    return body as {
      ok: boolean;
      order_code: string;
      extraction_status: string;
      verification_mode: string;
      auto_seeded_count: number;
      auto_seeded_parameters: string[];
      message: string;
    };
  },
};
