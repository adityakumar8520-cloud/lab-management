"""API request and response shapes (Pydantic schemas).

Models (models.py) describe how data is STORED in the database.
Schemas (this file) describe how data is VALIDATED and SENT to/from the frontend.
"""

from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

GenderType = Literal["Male", "Female", "Other"]
VisitType = Literal["Walk-in", "Follow-up", "Home Collection", "Doctor Referral"]
StaffRoleType = Literal["administrator", "receptionist", "technician", "approver"]


def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


# ---------------------------------------------------------------------------
# Dashboard schemas
# ---------------------------------------------------------------------------


class DashboardStats(BaseModel):
    """Original 4-card summary kept intact for backwards compatibility."""

    total_patients: int
    todays_patients: int
    total_tests: int
    pending_reports: int


class DashboardOverviewStats(BaseModel):
    total_patients: int
    todays_registrations: int
    todays_visits: int
    total_tests: int
    total_orders_booked: int
    samples_awaiting_processing: int
    results_awaiting_review: int
    reports_awaiting_approval: int
    completed_reports: int
    todays_revenue: float
    pending_payments: float


class RecentPatientItem(BaseModel):
    id: int
    patient_code: str
    full_name: str
    phone: str
    gender: str
    created_at: datetime
    visit_count: int


class RecentOrderItem(BaseModel):
    id: int
    order_code: str
    patient_id: int
    patient_code: str
    patient_name: str
    status: str
    created_at: datetime


class DailyRegistrationPoint(BaseModel):
    date: str
    label: str
    registrations: int
    visits: int


class TestStatisticItem(BaseModel):
    category: str
    test_count: int


class OrderStatusCount(BaseModel):
    status: str
    count: int


class OperationalAlert(BaseModel):
    severity: Literal["info", "warning", "urgent"]
    title: str
    detail: str


class DashboardOverview(BaseModel):
    stats: DashboardOverviewStats
    recent_registrations: List[RecentPatientItem]
    recent_orders: List[RecentOrderItem]
    pending_work: List[RecentOrderItem]
    daily_registrations: List[DailyRegistrationPoint]
    test_statistics: List[TestStatisticItem]
    order_status_breakdown: List[OrderStatusCount]
    alerts: List[OperationalAlert]


# ---------------------------------------------------------------------------
# Patient & Visit schemas
# ---------------------------------------------------------------------------


class PatientVisitCreate(BaseModel):
    doctor_id: Optional[int] = None
    referring_doctor: Optional[str] = Field(default=None, max_length=120)
    visit_type: VisitType = "Walk-in"
    notes: Optional[str] = Field(default=None, max_length=500)
    test_ids: List[int] = Field(default_factory=list)

    @field_validator("referring_doctor", "notes", mode="before")
    @classmethod
    def strip_text(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class PatientVisitRead(BaseModel):
    id: int
    visit_code: str
    patient_id: int
    doctor_id: Optional[int]
    visit_date: datetime
    referring_doctor: Optional[str]
    visit_type: str
    notes: Optional[str]
    created_at: datetime
    order_code: Optional[str] = None
    report_code: Optional[str] = None
    total_amount: float = 0.0

    model_config = {"from_attributes": True}


class PatientOrderSummary(BaseModel):
    id: int
    order_code: str
    report_code: Optional[str] = None
    visit_id: Optional[int]
    status: str
    total_amount: float = 0.0
    paid_amount: float = 0.0
    payment_status: str = "unpaid"
    test_names: List[str] = Field(default_factory=list)
    created_at: datetime

    model_config = {"from_attributes": True}


class PatientDuplicateCheckRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=5, max_length=20)
    date_of_birth: Optional[date] = None
    gender: Optional[GenderType] = None


class PatientDuplicateMatch(BaseModel):
    id: int
    patient_code: str
    full_name: str
    phone: str
    gender: str
    date_of_birth: Optional[date]
    age_years: Optional[int]
    match_reason: str


class PatientDuplicateCheckResponse(BaseModel):
    has_potential_duplicates: bool
    matches: List[PatientDuplicateMatch]


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = Field(default=None, ge=0, le=130)
    gender: GenderType
    phone: str = Field(min_length=7, max_length=20)
    address: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=120)
    doctor_id: Optional[int] = None
    referring_doctor: Optional[str] = Field(default=None, max_length=120)
    create_initial_visit: bool = True
    visit_type: VisitType = "Walk-in"
    visit_notes: Optional[str] = Field(default=None, max_length=500)
    test_ids: List[int] = Field(default_factory=list)
    allow_duplicate: bool = False

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(str(value).split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("phone", mode="before")
    @classmethod
    def clean_phone(cls, value: str) -> str:
        digits = "".join(ch for ch in str(value) if ch.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("Phone number must contain 7 to 15 digits.")
        return digits

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: Optional[str]) -> Optional[str]:
        cleaned = _clean_optional_text(value)
        if cleaned and ("@" not in cleaned or "." not in cleaned.split("@")[-1]):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("address", "referring_doctor", "visit_notes", mode="before")
    @classmethod
    def clean_optional(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)

    @model_validator(mode="after")
    def validate_age_or_dob(self) -> "PatientCreate":
        if self.date_of_birth is None and self.age_years is None:
            raise ValueError("Provide either date of birth or age in years.")
        if self.date_of_birth and self.date_of_birth > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return self


class PatientUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    date_of_birth: Optional[date] = None
    age_years: Optional[int] = Field(default=None, ge=0, le=130)
    gender: Optional[GenderType] = None
    phone: Optional[str] = Field(default=None, min_length=7, max_length=20)
    address: Optional[str] = Field(default=None, max_length=255)
    email: Optional[str] = Field(default=None, max_length=120)
    referring_doctor: Optional[str] = Field(default=None, max_length=120)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = " ".join(str(value).split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("phone", mode="before")
    @classmethod
    def clean_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        digits = "".join(ch for ch in str(value) if ch.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("Phone number must contain 7 to 15 digits.")
        return digits

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, value: Optional[str]) -> Optional[str]:
        cleaned = _clean_optional_text(value)
        if cleaned and ("@" not in cleaned or "." not in cleaned.split("@")[-1]):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("address", "referring_doctor", mode="before")
    @classmethod
    def clean_optional(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class PatientSummary(BaseModel):
    id: int
    patient_code: str
    full_name: str
    date_of_birth: Optional[date]
    age_years: Optional[int]
    display_age: Optional[int]
    gender: str
    phone: str
    address: Optional[str]
    email: Optional[str]
    doctor_id: Optional[int]
    referring_doctor: Optional[str]
    created_at: datetime
    visit_count: int
    order_count: int
    last_visit_at: Optional[datetime]


class PatientListResponse(BaseModel):
    items: List[PatientSummary]
    total: int


class PatientDetail(PatientSummary):
    updated_at: Optional[datetime]
    visits: List[PatientVisitRead]
    orders: List[PatientOrderSummary]

# ---------------------------------------------------------------------------
# Auth, Staff, Doctors, Settings & Audit Log schemas (Stage 1)
# ---------------------------------------------------------------------------


class StaffUserRead(BaseModel):
    id: int
    lab_id: int
    staff_code: str
    username: str
    full_name: str
    role: StaffRoleType
    designation: Optional[str]
    qualification: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    is_active: bool
    last_login_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=4, max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: StaffUserRead


class StaffUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=60)
    full_name: str = Field(min_length=2, max_length=120)
    role: StaffRoleType
    password: str = Field(min_length=6, max_length=128)
    designation: Optional[str] = Field(default=None, max_length=120)
    qualification: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)

    @field_validator("username", mode="before")
    @classmethod
    def clean_username(cls, value: str) -> str:
        cleaned = str(value).strip().lower()
        if not cleaned.replace("_", "").replace(".", "").isalnum():
            raise ValueError("Username may contain only letters, numbers, dots, or underscores.")
        return cleaned

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_staff_name(cls, value: str) -> str:
        return " ".join(str(value).split())

    @field_validator("designation", "qualification", "phone", "email", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class StaffUserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    role: Optional[StaffRoleType] = None
    designation: Optional[str] = Field(default=None, max_length=120)
    qualification: Optional[str] = Field(default=None, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)
    is_active: Optional[bool] = None

    @field_validator("designation", "qualification", "phone", "email", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class StaffPasswordReset(BaseModel):
    new_password: str = Field(min_length=6, max_length=128)


class DoctorRead(BaseModel):
    id: int
    lab_id: int
    doctor_code: str
    full_name: str
    specialization: Optional[str]
    qualification: Optional[str]
    clinic_name: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    address: Optional[str]
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DoctorCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    specialization: Optional[str] = Field(default=None, max_length=120)
    qualification: Optional[str] = Field(default=None, max_length=120)
    clinic_name: Optional[str] = Field(default=None, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_doc_name(cls, value: str) -> str:
        cleaned = " ".join(str(value).split())
        if len(cleaned) < 2:
            raise ValueError("Doctor name must be at least 2 characters.")
        return cleaned

    @field_validator("specialization", "qualification", "clinic_name", "phone", "email", "address", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class DoctorUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    specialization: Optional[str] = Field(default=None, max_length=120)
    qualification: Optional[str] = Field(default=None, max_length=120)
    clinic_name: Optional[str] = Field(default=None, max_length=160)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=255)
    is_active: Optional[bool] = None

    @field_validator("specialization", "qualification", "clinic_name", "phone", "email", "address", mode="before")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class LabSettingPublic(BaseModel):
    lab_name: str
    tagline: Optional[str]
    logo_data_url: Optional[str]

    model_config = {"from_attributes": True}


class LabSettingRead(BaseModel):
    id: int
    lab_code: str
    lab_name: str
    tagline: Optional[str]
    address: Optional[str]
    city: Optional[str] = None
    state: Optional[str] = None
    pin_code: Optional[str] = None
    phone: Optional[str]
    email: Optional[str]
    website: Optional[str]
    registration_number: Optional[str]
    accreditation_info: Optional[str]
    logo_data_url: Optional[str]
    report_header_note: Optional[str]
    report_footer_note: Optional[str]
    report_disclaimer: Optional[str]
    default_signatory_name: Optional[str]
    default_signatory_qualification: Optional[str] = None
    default_signatory_designation: Optional[str]
    default_signatory_reg_no: Optional[str] = None
    default_signatory_signature_data_url: Optional[str] = None
    show_patient_phone_on_report: bool
    report_accent_color: str = "#0f766e"
    report_header_style: str = "classic"
    letterhead_top_margin_mm: float = 14.0
    show_qr_code_on_report: bool = True
    show_specimen_on_report: bool = True
    public_base_url: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class LabSettingUpdate(BaseModel):
    lab_name: Optional[str] = Field(default=None, max_length=160)
    tagline: Optional[str] = Field(default=None, max_length=200)
    address: Optional[str] = Field(default=None, max_length=300)
    city: Optional[str] = Field(default=None, max_length=80)
    state: Optional[str] = Field(default=None, max_length=80)
    pin_code: Optional[str] = Field(default=None, max_length=20)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[str] = Field(default=None, max_length=120)
    website: Optional[str] = Field(default=None, max_length=160)
    registration_number: Optional[str] = Field(default=None, max_length=100)
    accreditation_info: Optional[str] = Field(default=None, max_length=160)
    logo_data_url: Optional[str] = None
    report_header_note: Optional[str] = Field(default=None, max_length=300)
    report_footer_note: Optional[str] = Field(default=None, max_length=300)
    report_disclaimer: Optional[str] = Field(default=None, max_length=500)
    default_signatory_name: Optional[str] = Field(default=None, max_length=120)
    default_signatory_qualification: Optional[str] = Field(default=None, max_length=120)
    default_signatory_designation: Optional[str] = Field(default=None, max_length=120)
    default_signatory_reg_no: Optional[str] = Field(default=None, max_length=100)
    default_signatory_signature_data_url: Optional[str] = None
    show_patient_phone_on_report: Optional[bool] = None
    report_accent_color: Optional[str] = Field(default=None, max_length=20)
    report_header_style: Optional[str] = Field(default=None, max_length=20)
    letterhead_top_margin_mm: Optional[float] = Field(default=None, ge=8.0, le=60.0)
    show_qr_code_on_report: Optional[bool] = None
    show_specimen_on_report: Optional[bool] = None
    public_base_url: Optional[str] = Field(default=None, max_length=200)

    @field_validator("report_accent_color")
    @classmethod
    def validate_accent_color(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        v = value.strip()
        if not (len(v) == 7 and v.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in v[1:])):
            raise ValueError("Accent color must be a valid 6-digit hex color (e.g. #0f766e).")
        return v.lower()

    @field_validator("report_header_style")
    @classmethod
    def validate_header_style(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        v = value.strip().lower()
        if v not in ("classic", "centered", "minimal", "preprinted"):
            raise ValueError("Header style must be classic, centered, minimal, or preprinted.")
        return v

    @field_validator("logo_data_url", "default_signatory_signature_data_url")
    @classmethod
    def validate_image_data_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return None
        allowed_prefixes = (
            "data:image/png;base64,",
            "data:image/jpeg;base64,",
            "data:image/jpg;base64,",
            "data:image/webp;base64,",
            "data:image/svg+xml;base64,",
        )
        if not value.startswith(allowed_prefixes):
            raise ValueError("Image must be a valid PNG, JPEG, WebP, or SVG data URL.")
        if len(value) > 2_000_000:
            raise ValueError("Image is too large (maximum ~1.5 MB).")
        return value


class BackupFileItem(BaseModel):
    filename: str
    size_bytes: int
    created_at: datetime


class BackupResponse(BaseModel):
    filename: str
    size_bytes: int
    message: str


class AuditLogRead(BaseModel):
    id: int
    staff_name: str
    staff_role: str
    action: str
    entity_type: str
    entity_id: Optional[str]
    summary: str
    created_at: datetime

    model_config = {"from_attributes": True}

# ---------------------------------------------------------------------------
# Test Catalogue, Parameters, Reference Intervals, Orders & Billing schemas
# ---------------------------------------------------------------------------

ResultType = Literal["numerical", "qualitative", "semi_quantitative", "titre"]


class ReferenceIntervalRead(BaseModel):
    id: int
    parameter_id: int
    gender: str
    age_min_years: Optional[float]
    age_max_years: Optional[float]
    sample_type: Optional[str] = None
    testing_method: Optional[str]
    effective_date: Optional[date] = None
    lower_limit: Optional[float]
    upper_limit: Optional[float]
    critical_low: Optional[float]
    critical_high: Optional[float]
    text_interval: Optional[str]
    notes: Optional[str]
    is_active: bool

    model_config = {"from_attributes": True}


class ReferenceIntervalCreate(BaseModel):
    gender: Literal["Any", "Male", "Female"] = "Any"
    age_min_years: Optional[float] = Field(default=None, ge=0, le=130)
    age_max_years: Optional[float] = Field(default=None, ge=0, le=130)
    sample_type: Optional[str] = Field(default=None, max_length=80)
    testing_method: Optional[str] = Field(default=None, max_length=120)
    effective_date: Optional[date] = None
    lower_limit: Optional[float] = None
    upper_limit: Optional[float] = None
    critical_low: Optional[float] = None
    critical_high: Optional[float] = None
    text_interval: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=300)


class ReferenceIntervalUpdate(BaseModel):
    gender: Optional[Literal["Any", "Male", "Female"]] = None
    age_min_years: Optional[float] = Field(default=None, ge=0, le=130)
    age_max_years: Optional[float] = Field(default=None, ge=0, le=130)
    sample_type: Optional[str] = Field(default=None, max_length=80)
    testing_method: Optional[str] = Field(default=None, max_length=120)
    effective_date: Optional[date] = None
    lower_limit: Optional[float] = None
    upper_limit: Optional[float] = None
    critical_low: Optional[float] = None
    critical_high: Optional[float] = None
    text_interval: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=300)
    is_active: Optional[bool] = None


class TestParameterRead(BaseModel):
    id: int
    test_id: int
    parameter_code: str
    parameter_name: str
    group_name: Optional[str]
    display_order: int
    result_type: str
    unit: Optional[str]
    specimen_type: Optional[str]
    testing_method: Optional[str]
    notes: Optional[str]
    is_enabled: bool
    reference_intervals: List[ReferenceIntervalRead] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class TestParameterCreate(BaseModel):
    parameter_code: str = Field(min_length=1, max_length=40)
    parameter_name: str = Field(min_length=1, max_length=140)
    group_name: Optional[str] = Field(default=None, max_length=100)
    display_order: int = Field(default=1, ge=1, le=999)
    result_type: ResultType = "numerical"
    unit: Optional[str] = Field(default=None, max_length=40)
    specimen_type: Optional[str] = Field(default=None, max_length=80)
    testing_method: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=300)
    is_enabled: bool = True


class TestParameterUpdate(BaseModel):
    parameter_name: Optional[str] = Field(default=None, min_length=1, max_length=140)
    group_name: Optional[str] = Field(default=None, max_length=100)
    display_order: Optional[int] = Field(default=None, ge=1, le=999)
    result_type: Optional[ResultType] = None
    unit: Optional[str] = Field(default=None, max_length=40)
    specimen_type: Optional[str] = Field(default=None, max_length=80)
    testing_method: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=300)
    is_enabled: Optional[bool] = None


class TestRead(BaseModel):
    id: int
    code: str
    name: str
    category: Optional[str]
    department: str
    price: float
    specimen_type: Optional[str]
    report_format: str
    display_order: int
    is_active: bool
    parameter_count: int = 0


class TestDetail(TestRead):
    parameters: List[TestParameterRead] = Field(default_factory=list)


class TestCreate(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    department: str = Field(min_length=2, max_length=80)
    price: float = Field(default=0.0, ge=0.0)
    specimen_type: Optional[str] = Field(default=None, max_length=80)
    report_format: str = Field(default="standard", max_length=40)
    display_order: int = Field(default=100, ge=1, le=9999)

    @field_validator("code", mode="before")
    @classmethod
    def clean_code(cls, value: str) -> str:
        return str(value).strip().upper()

    @field_validator("name", "department", mode="before")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return " ".join(str(value).split())


class TestUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    department: Optional[str] = Field(default=None, min_length=2, max_length=80)
    price: Optional[float] = Field(default=None, ge=0.0)
    specimen_type: Optional[str] = Field(default=None, max_length=80)
    report_format: Optional[str] = Field(default=None, max_length=40)
    display_order: Optional[int] = Field(default=None, ge=1, le=9999)
    is_active: Optional[bool] = None


class OrderItemRead(BaseModel):
    id: int
    test_id: int
    test_code_snapshot: str
    test_name_snapshot: str
    department_snapshot: str
    price_snapshot: float
    status: str

    model_config = {"from_attributes": True}


class OrderReportRow(BaseModel):
    id: int
    order_code: str
    report_code: Optional[str]
    patient_id: int
    patient_code: str
    patient_name: str
    patient_phone: str
    visit_id: Optional[int]
    visit_code: Optional[str]
    referring_doctor: str
    test_names: List[str]
    status: str
    total_amount: float
    paid_amount: float
    balance_amount: float
    payment_status: str
    result_entered_at: Optional[datetime]
    reviewed_at: Optional[datetime]
    approved_at: Optional[datetime]
    created_at: datetime
    items: List[OrderItemRead] = Field(default_factory=list)


class OrderListResponse(BaseModel):
    items: List[OrderReportRow]
    total: int


class OrderStatusUpdate(BaseModel):
    status: Literal["booked", "draft", "reviewed", "approved", "report_generated"]


class PaymentCreate(BaseModel):
    amount: float = Field(gt=0)
    payment_method: Literal["Cash", "UPI", "Card", "Bank Transfer"] = "Cash"
    reference_no: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = Field(default=None, max_length=255)


class PaymentRead(BaseModel):
    id: int
    order_id: int
    amount: float
    payment_method: str
    reference_no: Optional[str]
    notes: Optional[str]
    paid_at: datetime

    model_config = {"from_attributes": True}


class OrderCreatePayload(BaseModel):
    patient_id: int
    visit_id: int
    doctor_id: Optional[int] = None
    test_ids: List[int] = Field(min_length=1)
    discount_amount: float = Field(default=0.0, ge=0.0)


# ---------------------------------------------------------------------------
# Phase 2: Sample Management & Tracking schemas
# ---------------------------------------------------------------------------

SampleStatusType = Literal[
    "pending_collection",
    "collected",
    "received",
    "in_processing",
    "completed",
    "rejected",
]
SamplePriorityType = Literal["routine", "urgent", "stat"]


class SampleEventRead(BaseModel):
    id: int
    sample_id: int
    from_status: Optional[str]
    to_status: str
    staff_name: str
    staff_role: str
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class SampleLinkedTestItem(BaseModel):
    order_item_id: int
    test_code: str
    test_name: str
    department: str


class SampleRead(BaseModel):
    id: int
    sample_code: str
    order_id: int
    order_code: str
    report_code: Optional[str]
    patient_id: int
    patient_code: str
    patient_name: str
    patient_phone: str
    visit_id: Optional[int]
    visit_code: Optional[str]
    specimen_type: str
    container_type: Optional[str]
    status: SampleStatusType
    priority: SamplePriorityType
    volume_ml: Optional[float]
    storage_location: Optional[str]
    collection_notes: Optional[str]
    rejection_reason: Optional[str]
    is_recollection: bool
    parent_sample_id: Optional[int]
    is_delayed: bool = False
    collected_at: Optional[datetime]
    received_at: Optional[datetime]
    processing_started_at: Optional[datetime]
    completed_at: Optional[datetime]
    rejected_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    linked_tests: List[SampleLinkedTestItem] = Field(default_factory=list)


class SampleDetail(SampleRead):
    events: List[SampleEventRead] = Field(default_factory=list)


class SampleStats(BaseModel):
    total_samples: int
    pending_collection: int
    collected: int
    received: int
    in_processing: int
    completed: int
    rejected: int
    delayed_count: int
    orders_without_samples: int


class SampleListResponse(BaseModel):
    items: List[SampleRead]
    total: int
    stats: SampleStats


class SampleCreate(BaseModel):
    order_id: int
    specimen_type: str = Field(min_length=2, max_length=80)
    container_type: Optional[str] = Field(default=None, max_length=80)
    priority: SamplePriorityType = "routine"
    volume_ml: Optional[float] = Field(default=None, ge=0.0, le=5000.0)
    storage_location: Optional[str] = Field(default=None, max_length=80)
    collection_notes: Optional[str] = Field(default=None, max_length=300)
    order_item_ids: List[int] = Field(default_factory=list)

    @field_validator("specimen_type", "container_type", "storage_location", "collection_notes", mode="before")
    @classmethod
    def clean_sample_text(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class SampleStatusTransition(BaseModel):
    status: SampleStatusType
    notes: Optional[str] = Field(default=None, max_length=300)
    rejection_reason: Optional[str] = Field(default=None, max_length=300)
    storage_location: Optional[str] = Field(default=None, max_length=80)
    volume_ml: Optional[float] = Field(default=None, ge=0.0, le=5000.0)

    @field_validator("notes", "rejection_reason", "storage_location", mode="before")
    @classmethod
    def clean_transition_text(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_text(value)


class SampleRecollectRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=300)
    container_type: Optional[str] = Field(default=None, max_length=80)
    priority: SamplePriorityType = "urgent"


class SampleGenerateResult(BaseModel):
    created_count: int
    samples: List[SampleRead]


class SampleOrderCandidate(BaseModel):
    order_id: int
    order_code: str
    report_code: Optional[str]
    patient_code: str
    patient_name: str
    status: str
    item_count: int
    test_names: List[str]
    created_at: datetime


# ---------------------------------------------------------------------------
# Phase 3: Result Entry & Laboratory Report Generation schemas
# ---------------------------------------------------------------------------


class ResultQueueItem(BaseModel):
    order_id: int
    order_code: str
    report_code: Optional[str]
    patient_id: int
    patient_code: str
    patient_name: str
    patient_gender: str
    patient_age: Optional[int]
    referring_doctor: str
    order_status: str
    test_names: List[str]
    sample_codes: List[str]
    sample_status: str
    total_parameters: int
    entered_parameters: int
    abnormal_count: int
    has_generated_report: bool
    created_at: datetime
    result_entered_at: Optional[datetime]
    approved_at: Optional[datetime]


class ResultQueueResponse(BaseModel):
    items: List[ResultQueueItem]
    total: int


class ResultParameterRow(BaseModel):
    result_entry_id: Optional[int] = None
    order_item_id: Optional[int] = None
    test_id: int
    test_code: str
    test_name: str
    department: str
    parameter_id: Optional[int] = None
    parameter_code: str
    parameter_name: str
    group_name: Optional[str] = None
    result_type: str
    unit: Optional[str] = None
    reference_text: Optional[str] = None
    lower_limit: Optional[float] = None
    upper_limit: Optional[float] = None
    critical_low: Optional[float] = None
    critical_high: Optional[float] = None
    has_verified_interval: bool = False
    display_order: int = 1
    value_numeric: Optional[float] = None
    value_text: Optional[str] = None
    flag: Optional[str] = None
    remarks: Optional[str] = None


class ResultAuditItem(BaseModel):
    id: int
    parameter_name: str
    old_value: Optional[str]
    new_value: Optional[str]
    old_flag: Optional[str]
    new_flag: Optional[str]
    reason: Optional[str]
    staff_name: str
    staff_role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class GeneratedReportMeta(BaseModel):
    id: int
    order_id: int
    report_code: str
    version: int
    share_token: Optional[str] = None
    qr_url: Optional[str] = None
    pdf_filename: str
    approved_by_name: Optional[str]
    approved_by_designation: Optional[str]
    approved_at: Optional[datetime]
    generated_by_name: str
    generated_at: datetime

    model_config = {"from_attributes": True}


class ResultOrderSheet(BaseModel):
    order_id: int
    order_code: str
    report_code: Optional[str]
    order_status: str
    patient_id: int
    patient_code: str
    patient_name: str
    patient_gender: str
    patient_age: Optional[int]
    patient_phone: str
    referring_doctor: str
    visit_code: Optional[str]
    sample_codes: List[str]
    sample_status: str
    collection_date: Optional[datetime]
    received_date: Optional[datetime]
    result_entered_at: Optional[datetime]
    reviewed_at: Optional[datetime]
    approved_at: Optional[datetime]
    approved_by_name: Optional[str]
    created_at: datetime
    parameters: List[ResultParameterRow]
    audit_history: List[ResultAuditItem]
    generated_reports: List[GeneratedReportMeta]


class ResultValueInput(BaseModel):
    order_item_id: Optional[int] = None
    test_id: int
    parameter_id: Optional[int] = None
    parameter_code: str
    value_numeric: Optional[float] = None
    value_text: Optional[str] = Field(default=None, max_length=500)
    remarks: Optional[str] = Field(default=None, max_length=300)


class SaveResultsRequest(BaseModel):
    values: List[ResultValueInput]
    action: Literal["draft", "submit_for_approval"] = "draft"
    reason: Optional[str] = Field(default=None, max_length=300)


class ApproveReportRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=300)
