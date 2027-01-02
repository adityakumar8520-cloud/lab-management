"""Database tables (SQLAlchemy models).

Extends the existing LabPulse tables safely for Doctor addresses,
parameter-based Test Catalogue + Reference Intervals, Multi-Test Order Items,
Report IDs, and Payments.
"""

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

ORDER_STATUSES = ("booked", "draft", "reviewed", "approved", "report_generated")
SAMPLE_STATUSES = (
    "pending_collection",
    "collected",
    "received",
    "in_processing",
    "completed",
    "rejected",
)
SAMPLE_PRIORITIES = ("routine", "urgent", "stat")
CONTAINER_TYPES = (
    "EDTA Tube (Purple)",
    "SST / Gel Tube (Yellow)",
    "Plain Tube (Red)",
    "Sodium Fluoride (Grey)",
    "Sodium Citrate (Blue)",
    "Sterile Urine Container",
    "Sterile Stool Container",
    "Swab / Transport Media",
    "Other",
)
STAFF_ROLES = ("administrator", "receptionist", "technician", "approver")
TEST_DEPARTMENTS = (
    "HAEMATOLOGY",
    "BIOCHEMISTRY",
    "SEROLOGY / IMMUNOLOGY",
    "ENDOCRINOLOGY",
    "CLINICAL PATHOLOGY / MICROBIOLOGY",
    "OTHER",
)


class LabSetting(Base):
    """Laboratory branding, report header/footer, and tenant configuration."""

    __tablename__ = "lab_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    lab_name: Mapped[str] = mapped_column(String(160), default="")
    tagline: Mapped[Optional[str]] = mapped_column(String(200))
    address: Mapped[Optional[str]] = mapped_column(String(300))
    city: Mapped[Optional[str]] = mapped_column(String(80))
    state: Mapped[Optional[str]] = mapped_column(String(80))
    pin_code: Mapped[Optional[str]] = mapped_column(String(20))
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    email: Mapped[Optional[str]] = mapped_column(String(120))
    website: Mapped[Optional[str]] = mapped_column(String(160))
    registration_number: Mapped[Optional[str]] = mapped_column(String(100))
    accreditation_info: Mapped[Optional[str]] = mapped_column(String(160))
    logo_data_url: Mapped[Optional[str]] = mapped_column(Text)
    report_header_note: Mapped[Optional[str]] = mapped_column(String(300))
    report_footer_note: Mapped[Optional[str]] = mapped_column(String(300))
    report_disclaimer: Mapped[Optional[str]] = mapped_column(String(500))
    default_signatory_name: Mapped[Optional[str]] = mapped_column(String(120))
    default_signatory_qualification: Mapped[Optional[str]] = mapped_column(String(120))
    default_signatory_designation: Mapped[Optional[str]] = mapped_column(String(120))
    default_signatory_reg_no: Mapped[Optional[str]] = mapped_column(String(100))
    default_signatory_signature_data_url: Mapped[Optional[str]] = mapped_column(Text)
    show_patient_phone_on_report: Mapped[bool] = mapped_column(Boolean, default=True)
    # Phase 4: Report customization & QR online report viewing
    report_accent_color: Mapped[str] = mapped_column(String(20), default="#0f766e")
    report_header_style: Mapped[str] = mapped_column(
        String(20), default="classic"
    )  # classic | centered | minimal | preprinted
    letterhead_top_margin_mm: Mapped[float] = mapped_column(Float, default=14.0)
    show_qr_code_on_report: Mapped[bool] = mapped_column(Boolean, default=True)
    show_specimen_on_report: Mapped[bool] = mapped_column(Boolean, default=True)
    public_base_url: Mapped[Optional[str]] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class StaffUser(Base):
    """Authorized laboratory staff account (patients never have accounts)."""

    __tablename__ = "staff_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(ForeignKey("lab_settings.id"), default=1, index=True)
    staff_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(30), index=True)
    designation: Mapped[Optional[str]] = mapped_column(String(120))
    qualification: Mapped[Optional[str]] = mapped_column(String(120))
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class Doctor(Base):
    """Referring doctors directory."""

    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(ForeignKey("lab_settings.id"), default=1, index=True)
    doctor_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    specialization: Mapped[Optional[str]] = mapped_column(String(120))
    qualification: Mapped[Optional[str]] = mapped_column(String(120))
    clinic_name: Mapped[Optional[str]] = mapped_column(String(160))
    phone: Mapped[Optional[str]] = mapped_column(String(20))
    email: Mapped[Optional[str]] = mapped_column(String(120))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class AuditLog(Base):
    """Audit trail of important administrative and clinical workflow actions."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    staff_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("staff_users.id"), index=True
    )
    staff_name: Mapped[str] = mapped_column(String(120))
    staff_role: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    patient_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    age_years: Mapped[Optional[int]] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(10))
    phone: Mapped[str] = mapped_column(String(20), index=True)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    email: Mapped[Optional[str]] = mapped_column(String(120))
    doctor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("doctors.id"), index=True)
    referring_doctor: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    orders: Mapped[List["Order"]] = relationship(
        back_populates="patient", order_by="Order.created_at.desc()"
    )
    visits: Mapped[List["PatientVisit"]] = relationship(
        back_populates="patient", order_by="PatientVisit.visit_date.desc()"
    )


class PatientVisit(Base):
    """Represents one laboratory visit by a registered patient."""

    __tablename__ = "patient_visits"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    visit_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    doctor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("doctors.id"), index=True)
    visit_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    referring_doctor: Mapped[Optional[str]] = mapped_column(String(120))
    visit_type: Mapped[str] = mapped_column(String(30), default="Walk-in")
    notes: Mapped[Optional[str]] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    patient: Mapped["Patient"] = relationship(back_populates="visits")
    doctor: Mapped[Optional["Doctor"]] = relationship()
    orders: Mapped[List["Order"]] = relationship(back_populates="visit")


class Test(Base):
    """Configurable diagnostic test catalogue entry."""

    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    category: Mapped[Optional[str]] = mapped_column(String(80))
    department: Mapped[Optional[str]] = mapped_column(String(80), default="OTHER", index=True)
    price: Mapped[float] = mapped_column(Float, default=0.0)
    specimen_type: Mapped[Optional[str]] = mapped_column(String(80))
    report_format: Mapped[str] = mapped_column(String(40), default="standard")
    display_order: Mapped[int] = mapped_column(Integer, default=100)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    parameters: Mapped[List["TestParameter"]] = relationship(
        back_populates="test",
        order_by="TestParameter.display_order.asc()",
        cascade="all, delete-orphan",
    )


class TestParameter(Base):
    """Individual measurable or descriptive parameter inside a test template."""

    __tablename__ = "test_parameters"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"), index=True)
    parameter_code: Mapped[str] = mapped_column(String(40), index=True)
    parameter_name: Mapped[str] = mapped_column(String(140))
    group_name: Mapped[Optional[str]] = mapped_column(String(100))
    display_order: Mapped[int] = mapped_column(Integer, default=1)
    result_type: Mapped[str] = mapped_column(
        String(30), default="numerical"
    )  # numerical | qualitative | semi_quantitative | titre
    unit: Mapped[Optional[str]] = mapped_column(String(40))
    specimen_type: Mapped[Optional[str]] = mapped_column(String(80))
    testing_method: Mapped[Optional[str]] = mapped_column(String(120))
    notes: Mapped[Optional[str]] = mapped_column(String(300))
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    test: Mapped["Test"] = relationship(back_populates="parameters")
    reference_intervals: Mapped[List["ReferenceInterval"]] = relationship(
        back_populates="parameter",
        cascade="all, delete-orphan",
    )


class ReferenceInterval(Base):
    """Lab-configured biological reference interval (never invented automatically)."""

    __tablename__ = "reference_intervals"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    parameter_id: Mapped[int] = mapped_column(ForeignKey("test_parameters.id"), index=True)
    gender: Mapped[str] = mapped_column(String(16), default="Any")  # Any | Male | Female
    age_min_years: Mapped[Optional[float]] = mapped_column(Float)
    age_max_years: Mapped[Optional[float]] = mapped_column(Float)
    sample_type: Mapped[Optional[str]] = mapped_column(String(80))
    testing_method: Mapped[Optional[str]] = mapped_column(String(120))
    effective_date: Mapped[Optional[date]] = mapped_column(Date)
    lower_limit: Mapped[Optional[float]] = mapped_column(Float)
    upper_limit: Mapped[Optional[float]] = mapped_column(Float)
    critical_low: Mapped[Optional[float]] = mapped_column(Float)
    critical_high: Mapped[Optional[float]] = mapped_column(Float)
    text_interval: Mapped[Optional[str]] = mapped_column(String(200))
    notes: Mapped[Optional[str]] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    parameter: Mapped["TestParameter"] = relationship(back_populates="reference_intervals")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    report_code: Mapped[Optional[str]] = mapped_column(String(30), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    visit_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("patient_visits.id"), index=True
    )
    doctor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("doctors.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="booked", index=True)
    total_amount: Mapped[float] = mapped_column(Float, default=0.0)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0)
    paid_amount: Mapped[float] = mapped_column(Float, default=0.0)
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", index=True)
    result_entered_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    approved_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    patient: Mapped["Patient"] = relationship(back_populates="orders")
    visit: Mapped[Optional["PatientVisit"]] = relationship(back_populates="orders")
    doctor: Mapped[Optional["Doctor"]] = relationship()
    items: Mapped[List["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    payments: Mapped[List["Payment"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    """Individual test booked within an order/visit with historical snapshots."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"), index=True)
    test_code_snapshot: Mapped[str] = mapped_column(String(20))
    test_name_snapshot: Mapped[str] = mapped_column(String(120))
    department_snapshot: Mapped[str] = mapped_column(String(80))
    price_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="booked")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    order: Mapped["Order"] = relationship(back_populates="items")
    test: Mapped["Test"] = relationship()


class Payment(Base):
    """Billing payment transaction linked to a test order."""

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    amount: Mapped[float] = mapped_column(Float)
    payment_method: Mapped[str] = mapped_column(String(30), default="Cash")
    reference_no: Mapped[Optional[str]] = mapped_column(String(80))
    notes: Mapped[Optional[str]] = mapped_column(String(255))
    received_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    paid_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)

    order: Mapped["Order"] = relationship(back_populates="payments")


class Sample(Base):
    """Physical laboratory specimen linked to an order with barcode-ready ID & lifecycle tracking."""

    __tablename__ = "samples"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    sample_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    visit_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("patient_visits.id"), index=True
    )
    specimen_type: Mapped[str] = mapped_column(String(80), index=True)
    container_type: Mapped[Optional[str]] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(
        String(30), default="pending_collection", index=True
    )
    priority: Mapped[str] = mapped_column(String(20), default="routine", index=True)
    volume_ml: Mapped[Optional[float]] = mapped_column(Float)
    storage_location: Mapped[Optional[str]] = mapped_column(String(80))
    collection_notes: Mapped[Optional[str]] = mapped_column(String(300))
    rejection_reason: Mapped[Optional[str]] = mapped_column(String(300))
    is_recollection: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_sample_id: Mapped[Optional[int]] = mapped_column(ForeignKey("samples.id"))

    collected_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    collected_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    received_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    processing_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    processed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    rejected_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    order: Mapped["Order"] = relationship()
    patient: Mapped["Patient"] = relationship()
    visit: Mapped[Optional["PatientVisit"]] = relationship()
    item_links: Mapped[List["SampleOrderItem"]] = relationship(
        back_populates="sample", cascade="all, delete-orphan"
    )
    events: Mapped[List["SampleEvent"]] = relationship(
        back_populates="sample",
        order_by="SampleEvent.created_at.desc()",
        cascade="all, delete-orphan",
    )


class SampleOrderItem(Base):
    """Links a physical sample tube/container to the order test items processed from it."""

    __tablename__ = "sample_order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("samples.id"), index=True)
    order_item_id: Mapped[int] = mapped_column(ForeignKey("order_items.id"), index=True)

    sample: Mapped["Sample"] = relationship(back_populates="item_links")
    order_item: Mapped["OrderItem"] = relationship()


class SampleEvent(Base):
    """Chain-of-custody lifecycle event log for each sample."""

    __tablename__ = "sample_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("samples.id"), index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), index=True)
    staff_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("staff_users.id"), index=True
    )
    staff_name: Mapped[str] = mapped_column(String(120))
    staff_role: Mapped[str] = mapped_column(String(30))
    notes: Mapped[Optional[str]] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)

    sample: Mapped["Sample"] = relationship(back_populates="events")


class ResultEntry(Base):
    """Parameter-level laboratory test result linked to an order and test item."""

    __tablename__ = "result_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    order_item_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("order_items.id"), index=True
    )
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"), index=True)
    parameter_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("test_parameters.id"), index=True
    )

    test_code_snapshot: Mapped[str] = mapped_column(String(20))
    test_name_snapshot: Mapped[str] = mapped_column(String(120))
    department_snapshot: Mapped[str] = mapped_column(String(80))
    parameter_code_snapshot: Mapped[str] = mapped_column(String(40))
    parameter_name_snapshot: Mapped[str] = mapped_column(String(140))
    group_name_snapshot: Mapped[Optional[str]] = mapped_column(String(100))
    result_type_snapshot: Mapped[str] = mapped_column(String(30), default="numerical")
    unit_snapshot: Mapped[Optional[str]] = mapped_column(String(40))
    reference_text_snapshot: Mapped[Optional[str]] = mapped_column(String(200))
    lower_limit_snapshot: Mapped[Optional[float]] = mapped_column(Float)
    upper_limit_snapshot: Mapped[Optional[float]] = mapped_column(Float)
    display_order: Mapped[int] = mapped_column(Integer, default=1)

    value_numeric: Mapped[Optional[float]] = mapped_column(Float)
    value_text: Mapped[Optional[str]] = mapped_column(String(500))
    flag: Mapped[Optional[str]] = mapped_column(
        String(20), index=True
    )  # low | normal | high | critical_low | critical_high | abnormal | pending
    remarks: Mapped[Optional[str]] = mapped_column(String(300))

    entered_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    entered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class ResultAuditEntry(Base):
    """Immutable audit trail for parameter result changes."""

    __tablename__ = "result_audit_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    result_entry_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("result_entries.id"), index=True
    )
    parameter_name: Mapped[str] = mapped_column(String(140))
    old_value: Mapped[Optional[str]] = mapped_column(String(500))
    new_value: Mapped[Optional[str]] = mapped_column(String(500))
    old_flag: Mapped[Optional[str]] = mapped_column(String(20))
    new_flag: Mapped[Optional[str]] = mapped_column(String(20))
    reason: Mapped[Optional[str]] = mapped_column(String(300))
    staff_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("staff_users.id"), index=True
    )
    staff_name: Mapped[str] = mapped_column(String(120))
    staff_role: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class GeneratedReport(Base):
    """Preserved immutable snapshot of an approved & generated laboratory PDF report."""

    __tablename__ = "generated_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    report_code: Mapped[str] = mapped_column(String(30), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    share_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True)
    snapshot_json: Mapped[str] = mapped_column(Text)
    pdf_filename: Mapped[str] = mapped_column(String(160))
    approved_by_name: Mapped[Optional[str]] = mapped_column(String(120))
    approved_by_designation: Mapped[Optional[str]] = mapped_column(String(120))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    generated_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    generated_by_name: Mapped[str] = mapped_column(String(120))
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class ReportSourceUpload(Base):
    """Source image uploaded from phone/laptop for direct result entry & AI double-check."""

    __tablename__ = "report_source_uploads"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    filename: Mapped[str] = mapped_column(String(180))
    content_type: Mapped[str] = mapped_column(String(60))
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    image_data_url: Mapped[str] = mapped_column(Text)
    extraction_status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True
    )  # pending | extracted | manual_review_required | verified | mismatch
    verification_mode: Mapped[str] = mapped_column(
        String(32), default="manual_review_required"
    )  # gemini_vision | manual_review_required
    extracted_json: Mapped[Optional[str]] = mapped_column(Text)
    verification_json: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(String(500))
    uploaded_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    uploaded_by_name: Mapped[str] = mapped_column(String(120))
    verified_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    verified_by_name: Mapped[Optional[str]] = mapped_column(String(120))
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class PhoneUploadSession(Base):
    """Short-lived QR/link session allowing technicians to upload result photos from a phone."""

    __tablename__ = "phone_upload_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    lab_id: Mapped[int] = mapped_column(Integer, default=1, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True
    )  # pending | uploaded | expired
    upload_id: Mapped[Optional[int]] = mapped_column(ForeignKey("report_source_uploads.id"))
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("staff_users.id"))
    created_by_name: Mapped[str] = mapped_column(String(120))
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
