// TypeScript shapes matching backend/app/schemas.py.

export type GenderType = "Male" | "Female" | "Other";
export type VisitType = "Walk-in" | "Follow-up" | "Home Collection" | "Doctor Referral";

export interface DashboardStats {
  total_patients: number;
  todays_patients: number;
  total_tests: number;
  pending_reports: number;
}

export interface DashboardOverviewStats {
  total_patients: number;
  todays_registrations: number;
  todays_visits: number;
  total_tests: number;
  total_orders_booked: number;
  samples_awaiting_processing: number;
  results_awaiting_review: number;
  reports_awaiting_approval: number;
  completed_reports: number;
  todays_revenue: number;
  pending_payments: number;
}

export interface RecentPatientItem {
  id: number;
  patient_code: string;
  full_name: string;
  phone: string;
  gender: string;
  created_at: string;
  visit_count: number;
}

export interface RecentOrderItem {
  id: number;
  order_code: string;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  status: string;
  created_at: string;
}

export interface DailyRegistrationPoint {
  date: string;
  label: string;
  registrations: number;
  visits: number;
}

export interface TestStatisticItem {
  category: string;
  test_count: number;
}

export interface OrderStatusCount {
  status: string;
  count: number;
}

export interface OperationalAlert {
  severity: "info" | "warning" | "urgent";
  title: string;
  detail: string;
}

export interface DashboardOverview {
  stats: DashboardOverviewStats;
  recent_registrations: RecentPatientItem[];
  recent_orders: RecentOrderItem[];
  pending_work: RecentOrderItem[];
  daily_registrations: DailyRegistrationPoint[];
  test_statistics: TestStatisticItem[];
  order_status_breakdown: OrderStatusCount[];
  alerts: OperationalAlert[];
}

export interface PatientOrderSummary {
  id: number;
  order_code: string;
  report_code: string | null;
  visit_id: number | null;
  status: string;
  total_amount: number;
  paid_amount: number;
  payment_status: string;
  test_names: string[];
  created_at: string;
}

export interface PatientSummary {
  id: number;
  patient_code: string;
  full_name: string;
  date_of_birth: string | null;
  age_years: number | null;
  display_age: number | null;
  gender: GenderType;
  phone: string;
  address: string | null;
  email: string | null;
  doctor_id: number | null;
  referring_doctor: string | null;
  created_at: string;
  visit_count: number;
  order_count: number;
  last_visit_at: string | null;
}

export interface PatientDetail extends PatientSummary {
  updated_at: string | null;
  visits: PatientVisit[];
  orders: PatientOrderSummary[];
}

export interface PatientListResponse {
  items: PatientSummary[];
  total: number;
}

export interface PatientDuplicateMatch {
  id: number;
  patient_code: string;
  full_name: string;
  phone: string;
  gender: string;
  date_of_birth: string | null;
  age_years: number | null;
  match_reason: string;
}

export interface PatientDuplicateCheckResponse {
  has_potential_duplicates: boolean;
  matches: PatientDuplicateMatch[];
}

export interface PatientCreatePayload {
  full_name: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  gender: GenderType;
  phone: string;
  address?: string | null;
  email?: string | null;
  doctor_id?: number | null;
  referring_doctor?: string | null;
  create_initial_visit?: boolean;
  visit_type?: VisitType;
  visit_notes?: string | null;
  test_ids?: number[];
  allow_duplicate?: boolean;
}

export interface PatientUpdatePayload {
  full_name?: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  gender?: GenderType;
  phone?: string;
  address?: string | null;
  email?: string | null;
  referring_doctor?: string | null;
}

export interface PatientVisitCreatePayload {
  doctor_id?: number | null;
  referring_doctor?: string | null;
  visit_type: VisitType;
  notes?: string | null;
  test_ids?: number[];
}

export interface PatientVisit {
  id: number;
  visit_code: string;
  patient_id: number;
  doctor_id: number | null;
  visit_date: string;
  referring_doctor: string | null;
  visit_type: string;
  notes: string | null;
  created_at: string;
  order_code?: string | null;
  report_code?: string | null;
  total_amount?: number;
}

export type StaffRole = "administrator" | "receptionist" | "technician" | "approver";

export interface StaffUser {
  id: number;
  lab_id: number;
  staff_code: string;
  username: string;
  full_name: string;
  role: StaffRole;
  designation: string | null;
  qualification: string | null;
  phone: string | null;
  email: string | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: StaffUser;
}

export interface StaffCreatePayload {
  username: string;
  full_name: string;
  role: StaffRole;
  password: string;
  designation?: string | null;
  qualification?: string | null;
  phone?: string | null;
  email?: string | null;
}

export interface StaffUpdatePayload {
  full_name?: string;
  role?: StaffRole;
  designation?: string | null;
  qualification?: string | null;
  phone?: string | null;
  email?: string | null;
  is_active?: boolean;
}

export interface Doctor {
  id: number;
  lab_id: number;
  doctor_code: string;
  full_name: string;
  specialization: string | null;
  qualification: string | null;
  clinic_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  is_active: boolean;
  created_at: string;
}

export interface LabSettingPublic {
  lab_name: string;
  tagline: string | null;
  logo_data_url: string | null;
}

export interface LabSetting {
  id: number;
  lab_code: string;
  lab_name: string;
  tagline: string | null;
  address: string | null;
  city: string | null;
  state: string | null;
  pin_code: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  registration_number: string | null;
  accreditation_info: string | null;
  logo_data_url: string | null;
  report_header_note: string | null;
  report_footer_note: string | null;
  report_disclaimer: string | null;
  default_signatory_name: string | null;
  default_signatory_qualification: string | null;
  default_signatory_designation: string | null;
  default_signatory_reg_no: string | null;
  default_signatory_signature_data_url: string | null;
  show_patient_phone_on_report: boolean;
  report_accent_color?: string;
  report_header_style?: "classic" | "centered" | "minimal" | "preprinted";
  letterhead_top_margin_mm?: number;
  show_qr_code_on_report?: boolean;
  show_specimen_on_report?: boolean;
  public_base_url?: string | null;
  updated_at: string;
}

export interface LabSettingUpdatePayload {
  lab_name?: string;
  tagline?: string | null;
  address?: string | null;
  city?: string | null;
  state?: string | null;
  pin_code?: string | null;
  phone?: string | null;
  email?: string | null;
  website?: string | null;
  registration_number?: string | null;
  accreditation_info?: string | null;
  logo_data_url?: string | null;
  report_header_note?: string | null;
  report_footer_note?: string | null;
  report_disclaimer?: string | null;
  default_signatory_name?: string | null;
  default_signatory_qualification?: string | null;
  default_signatory_designation?: string | null;
  default_signatory_reg_no?: string | null;
  default_signatory_signature_data_url?: string | null;
  show_patient_phone_on_report?: boolean;
  report_accent_color?: string;
  report_header_style?: "classic" | "centered" | "minimal" | "preprinted";
  letterhead_top_margin_mm?: number;
  show_qr_code_on_report?: boolean;
  show_specimen_on_report?: boolean;
  public_base_url?: string | null;
}

export interface BackupFileItem {
  filename: string;
  size_bytes: number;
  created_at: string;
}

export interface BackupResponse {
  filename: string;
  size_bytes: number;
  message: string;
}

export interface AuditLogItem {
  id: number;
  staff_name: string;
  staff_role: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  summary: string;
  created_at: string;
}

export type ResultType = "numerical" | "qualitative" | "semi_quantitative" | "titre";

export interface ReferenceInterval {
  id: number;
  parameter_id: number;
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
}

export interface TestParameter {
  id: number;
  test_id: number;
  parameter_code: string;
  parameter_name: string;
  group_name: string | null;
  display_order: number;
  result_type: ResultType;
  unit: string | null;
  specimen_type: string | null;
  testing_method: string | null;
  notes: string | null;
  is_enabled: boolean;
  reference_intervals: ReferenceInterval[];
}

export interface TestItem {
  id: number;
  code: string;
  name: string;
  category: string | null;
  department: string;
  price: number;
  specimen_type: string | null;
  report_format: string;
  display_order: number;
  is_active: boolean;
  parameter_count: number;
}

export interface TestDetail extends TestItem {
  parameters: TestParameter[];
}

export interface OrderItemRecord {
  id: number;
  test_id: number;
  test_code_snapshot: string;
  test_name_snapshot: string;
  department_snapshot: string;
  price_snapshot: number;
  status: string;
}

export interface OrderReportRow {
  id: number;
  order_code: string;
  report_code: string | null;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  patient_phone: string;
  visit_id: number | null;
  visit_code: string | null;
  referring_doctor: string;
  test_names: string[];
  status: "booked" | "draft" | "reviewed" | "approved" | "report_generated";
  total_amount: number;
  paid_amount: number;
  balance_amount: number;
  payment_status: "unpaid" | "partial" | "paid";
  result_entered_at: string | null;
  reviewed_at: string | null;
  approved_at: string | null;
  created_at: string;
  items: OrderItemRecord[];
}

export interface OrderListResponse {
  items: OrderReportRow[];
  total: number;
}

export interface PaymentRecord {
  id: number;
  order_id: number;
  amount: number;
  payment_method: string;
  reference_no: string | null;
  notes: string | null;
  paid_at: string;
}

export type SampleStatus =
  | "pending_collection"
  | "collected"
  | "received"
  | "in_processing"
  | "completed"
  | "rejected";

export type SamplePriority = "routine" | "urgent" | "stat";

export interface SampleEvent {
  id: number;
  sample_id: number;
  from_status: string | null;
  to_status: string;
  staff_name: string;
  staff_role: string;
  notes: string | null;
  created_at: string;
}

export interface SampleLinkedTestItem {
  order_item_id: number;
  test_code: string;
  test_name: string;
  department: string;
}

export interface SampleRecord {
  id: number;
  sample_code: string;
  order_id: number;
  order_code: string;
  report_code: string | null;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  patient_phone: string;
  visit_id: number | null;
  visit_code: string | null;
  specimen_type: string;
  container_type: string | null;
  status: SampleStatus;
  priority: SamplePriority;
  volume_ml: number | null;
  storage_location: string | null;
  collection_notes: string | null;
  rejection_reason: string | null;
  is_recollection: boolean;
  parent_sample_id: number | null;
  is_delayed: boolean;
  collected_at: string | null;
  received_at: string | null;
  processing_started_at: string | null;
  completed_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
  linked_tests: SampleLinkedTestItem[];
}

export interface SampleDetail extends SampleRecord {
  events: SampleEvent[];
}

export interface SampleStats {
  total_samples: number;
  pending_collection: number;
  collected: number;
  received: number;
  in_processing: number;
  completed: number;
  rejected: number;
  delayed_count: number;
  orders_without_samples: number;
}

export interface SampleListResponse {
  items: SampleRecord[];
  total: number;
  stats: SampleStats;
}

export interface SampleOrderCandidate {
  order_id: number;
  order_code: string;
  report_code: string | null;
  patient_code: string;
  patient_name: string;
  status: string;
  item_count: number;
  test_names: string[];
  created_at: string;
}

export interface SampleGenerateResult {
  created_count: number;
  samples: SampleRecord[];
}

// Phase 3: Result Entry & Report Generation

export interface ResultQueueItem {
  order_id: number;
  order_code: string;
  report_code: string | null;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  patient_gender: string;
  patient_age: number | null;
  referring_doctor: string;
  order_status: string;
  test_names: string[];
  sample_codes: string[];
  sample_status: string;
  total_parameters: number;
  entered_parameters: number;
  abnormal_count: number;
  has_generated_report: boolean;
  created_at: string;
  result_entered_at: string | null;
  approved_at: string | null;
}

export interface ResultQueueResponse {
  items: ResultQueueItem[];
  total: number;
}

export interface ResultParameterRow {
  result_entry_id: number | null;
  order_item_id: number | null;
  test_id: number;
  test_code: string;
  test_name: string;
  department: string;
  parameter_id: number | null;
  parameter_code: string;
  parameter_name: string;
  group_name: string | null;
  result_type: string;
  unit: string | null;
  reference_text: string | null;
  lower_limit: number | null;
  upper_limit: number | null;
  critical_low: number | null;
  critical_high: number | null;
  has_verified_interval: boolean;
  display_order: number;
  value_numeric: number | null;
  value_text: string | null;
  flag: string | null;
  remarks: string | null;
}

export interface ResultAuditItem {
  id: number;
  parameter_name: string;
  old_value: string | null;
  new_value: string | null;
  old_flag: string | null;
  new_flag: string | null;
  reason: string | null;
  staff_name: string;
  staff_role: string;
  created_at: string;
}

export interface GeneratedReportMeta {
  id: number;
  order_id: number;
  report_code: string;
  version: number;
  share_token?: string | null;
  qr_url?: string | null;
  pdf_filename: string;
  approved_by_name: string | null;
  approved_by_designation: string | null;
  approved_at: string | null;
  generated_by_name: string;
  generated_at: string;
}

export interface ReportSourceUpload {
  id: number;
  order_id: number;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  image_data_url: string;
  extraction_status: "pending" | "extracted" | "manual_review_required" | "verified" | "mismatch";
  verification_mode: "gemini_vision" | "manual_review_required";
  extracted: Array<{
    parameter_id: number;
    parameter_code?: string;
    parameter_name?: string;
    value_numeric?: number | null;
    value_text?: string | null;
    unit_seen?: string | null;
    confidence?: string | null;
  }>;
  verification: {
    verification_mode: string;
    status: string;
    summary: string;
    mismatches_count: number;
    checks: Array<{
      parameter_id?: number;
      parameter_code?: string;
      parameter_name?: string;
      entered_value?: string;
      image_value?: string | null;
      status: string;
      note?: string;
    }>;
  } | null;
  notes: string | null;
  uploaded_by_name: string;
  verified_by_name: string | null;
  verified_at: string | null;
  created_at: string | null;
  auto_seeded_count?: number;
  auto_seeded_parameters?: string[];
}

export interface PhoneUploadSession {
  token: string;
  order_id: number;
  order_code: string;
  upload_url: string;
  qr_svg_data_url: string;
  status: "pending" | "uploaded" | "expired";
  expires_at: string;
}

export interface PublicPhoneUploadInfo {
  token: string;
  status: "pending" | "uploaded" | "expired";
  expires_at: string;
  order_code: string;
  patient_name: string;
  tests: string[];
}

export interface PublicReportView {
  verified: boolean;
  report_code: string;
  version: number;
  share_token: string;
  generated_at: string | null;
  approved_at: string | null;
  approved_by_name: string | null;
  approved_by_qualification: string | null;
  approved_by_designation: string | null;
  lab: {
    lab_name: string;
    tagline: string | null;
    address: string | null;
    city: string | null;
    state: string | null;
    pin_code: string | null;
    phone: string | null;
    email: string | null;
    website: string | null;
    registration_number: string | null;
    accreditation_info: string | null;
    logo_data_url: string | null;
    report_accent_color: string;
    report_disclaimer: string | null;
    report_footer_note: string | null;
  };
  patient: {
    code: string;
    name: string;
    age: number | null;
    gender: string;
    phone: string | null;
  };
  order: {
    order_code: string;
    referring_doctor: string;
    sample_codes: string[];
    collection_date: string | null;
  };
  parameters: Array<{
    department?: string;
    test_name?: string;
    group_name?: string | null;
    parameter_name: string;
    value_numeric: number | null;
    value_text: string | null;
    unit: string | null;
    reference_text: string | null;
    flag: string | null;
  }>;
}

export interface ResultOrderSheet {
  order_id: number;
  order_code: string;
  report_code: string | null;
  order_status: string;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  patient_gender: string;
  patient_age: number | null;
  patient_phone: string;
  referring_doctor: string;
  visit_code: string | null;
  sample_codes: string[];
  sample_status: string;
  collection_date: string | null;
  received_date: string | null;
  result_entered_at: string | null;
  reviewed_at: string | null;
  approved_at: string | null;
  approved_by_name: string | null;
  created_at: string;
  parameters: ResultParameterRow[];
  audit_history: ResultAuditItem[];
  generated_reports: GeneratedReportMeta[];
}

export interface ResultValueInput {
  order_item_id: number | null;
  test_id: number;
  parameter_id: number | null;
  parameter_code: string;
  value_numeric?: number | null;
  value_text?: string | null;
  remarks?: string | null;
}
