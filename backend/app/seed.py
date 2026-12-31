"""Seed and non-destructive bootstrap helpers for LabPulse LIMS."""

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .catalogue_seed import ensure_default_reference_intervals, ensure_test_catalogue
from .database import Base, SessionLocal, engine
from .db_migrations import ensure_schema_columns
from .models import Doctor, LabSetting, Order, Patient, PatientVisit, StaffUser
from .security import hash_password

DUMMY_PATIENTS = [
    ("Aarav Sharma", date(1990, 4, 12), "Male", "9000000001", 0, "Dr. R. Kulkarni"),
    ("Priya Verma", date(1985, 9, 3), "Female", "9000000002", 0, "Dr. S. Deshmukh"),
    ("Rohan Mehta", date(2001, 1, 25), "Male", "9000000003", 0, None),
    ("Sneha Patil", date(1978, 11, 30), "Female", "9000000004", 1, "Dr. A. Gokhale"),
    ("Imran Khan", date(1969, 6, 18), "Male", "9000000005", 1, "Dr. R. Kulkarni"),
    ("Anita Joshi", date(1995, 2, 7), "Female", "9000000006", 2, None),
    ("Vikram Singh", date(1982, 8, 21), "Male", "9000000007", 3, "Dr. M. Iyer"),
    ("Kavita Rao", date(1974, 12, 9), "Female", "9000000008", 5, "Dr. S. Deshmukh"),
    ("Suresh Nair", date(1958, 3, 14), "Male", "9000000009", 7, "Dr. A. Gokhale"),
    ("Meera Iyer", date(1999, 7, 29), "Female", "9000000010", 10, None),
    ("Deepak Yadav", date(1988, 10, 5), "Male", "9000000011", 14, "Dr. M. Iyer"),
    ("Fatima Sheikh", date(1992, 5, 16), "Female", "9000000012", 20, None),
]

DUMMY_ORDER_STATUSES = [
    "booked", "booked", "draft", "draft", "reviewed", "approved", "approved", "approved",
]

DEFAULT_STAFF = [
    ("STF-0001", "admin", "Dr. Ananya Deshpande", "administrator", "Lab Director", "MD (Pathology)", "Admin@123"),
    ("STF-0002", "reception", "Neha Kulkarni", "receptionist", "Front Desk Coordinator", "B.Sc", "Recep@123"),
    ("STF-0003", "tech", "Rajesh Verma", "technician", "Senior Lab Technician", "DMLT", "Tech@123"),
    ("STF-0004", "approver", "Dr. Sameer Joshi", "approver", "Consultant Pathologist", "MD (Pathology)", "Approve@123"),
]

WALK_IN_LABELS = {"self", "walk-in", "walk in", "self-referred", "walk-in / self-referred"}


def _age_on(dob: date, ref_date: date) -> int:
    return ref_date.year - dob.year - ((ref_date.month, ref_date.day) < (dob.month, dob.day))


def ensure_stage1_bootstrap(db: Session) -> None:
    """Safely ensure LabSetting, starter staff, backfilled doctors, tests, and report codes exist."""
    setting = db.get(LabSetting, 1)
    if setting is None:
        setting = LabSetting(
            id=1,
            lab_code="LAB-0001",
            lab_name="",
            tagline=None,
            address=None,
            city=None,
            state=None,
            pin_code=None,
            phone=None,
            email=None,
            website=None,
            registration_number=None,
            accreditation_info=None,
            logo_data_url=None,
            report_header_note=None,
            report_footer_note=None,
            report_disclaimer=None,
            default_signatory_name=None,
            default_signatory_qualification=None,
            default_signatory_designation=None,
            default_signatory_reg_no=None,
            default_signatory_signature_data_url=None,
            show_patient_phone_on_report=True,
        )
        db.add(setting)
        db.flush()

    if db.scalar(select(StaffUser.id).limit(1)) is None:
        for code, username, full_name, role, designation, qualification, raw_pw in DEFAULT_STAFF:
            db.add(
                StaffUser(
                    lab_id=setting.id,
                    staff_code=code,
                    username=username,
                    full_name=full_name,
                    role=role,
                    designation=designation,
                    qualification=qualification,
                    password_hash=hash_password(raw_pw),
                    is_active=True,
                )
            )
        db.flush()

    existing_docs = {
        d.full_name.lower(): d
        for d in db.scalars(select(Doctor).where(Doctor.lab_id == setting.id)).all()
    }
    doc_counter = len(existing_docs)

    # Deactivate legacy placeholder 'self' doctor entry while preserving historical FK links.
    for key, doc in existing_docs.items():
        if key in WALK_IN_LABELS and doc.is_active:
            doc.is_active = False

    def _get_or_create_doctor(name: str) -> Doctor | None:
        nonlocal doc_counter
        cleaned = " ".join(name.split())
        key = cleaned.lower()
        if not cleaned or key in WALK_IN_LABELS:
            return None
        if key in existing_docs:
            return existing_docs[key]
        doc_counter += 1
        doc = Doctor(
            lab_id=setting.id,
            doctor_code=f"DOC-{doc_counter:04d}",
            full_name=cleaned,
            specialization="General Medicine",
            is_active=True,
        )
        db.add(doc)
        db.flush()
        existing_docs[key] = doc
        return doc

    for patient in db.scalars(select(Patient)).all():
        if patient.referring_doctor and patient.doctor_id is None:
            doc = _get_or_create_doctor(patient.referring_doctor)
            if doc is not None:
                patient.doctor_id = doc.id

    for visit in db.scalars(select(PatientVisit)).all():
        if visit.referring_doctor and visit.doctor_id is None:
            doc = _get_or_create_doctor(visit.referring_doctor)
            if doc is not None:
                visit.doctor_id = doc.id

    # Backfill unique LP-R-YYYY-XXXXXX report_code on legacy orders that lack one.
    orders = db.scalars(select(Order).order_by(Order.id.asc())).all()
    max_seq = 0
    for order in orders:
        if order.report_code and "-" in order.report_code:
            tail = order.report_code.rsplit("-", 1)[-1]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    for order in orders:
        if not order.report_code:
            max_seq += 1
            year = order.created_at.year if order.created_at else date.today().year
            order.report_code = f"LP-R-{year}-{max_seq:06d}"
        if order.status == "draft" and order.result_entered_at is None:
            order.result_entered_at = order.created_at
        if order.status == "reviewed" and order.reviewed_at is None:
            order.reviewed_at = order.created_at
            order.result_entered_at = order.result_entered_at or order.created_at
        if order.status == "approved" and order.approved_at is None:
            order.approved_at = order.created_at
            order.reviewed_at = order.reviewed_at or order.created_at
            order.result_entered_at = order.result_entered_at or order.created_at

    db.commit()
    ensure_test_catalogue(db, lab_id=setting.id)
    ensure_default_reference_intervals(db, lab_id=setting.id)


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)

    with SessionLocal() as db:
        ensure_stage1_bootstrap(db)
        has_patients = db.scalar(select(Patient.id).limit(1)) is not None
        today = date.today()

        if not has_patients:
            now = datetime.now()
            patients = []
            for index, (name, dob, gender, phone, days_ago, doctor) in enumerate(
                DUMMY_PATIENTS, start=1
            ):
                created = now - timedelta(days=days_ago)
                patients.append(
                    Patient(
                        lab_id=1,
                        patient_code=f"P-{index:04d}",
                        full_name=name,
                        date_of_birth=dob,
                        age_years=_age_on(dob, today),
                        gender=gender,
                        phone=phone,
                        address="Dummy address",
                        referring_doctor=doctor,
                        created_at=created,
                        updated_at=created,
                    )
                )
            db.add_all(patients)
            db.flush()

            visits = []
            for index, patient in enumerate(patients, start=1):
                visit = PatientVisit(
                    lab_id=1,
                    visit_code=f"VIS-{index:04d}",
                    patient_id=patient.id,
                    visit_date=patient.created_at,
                    referring_doctor=patient.referring_doctor,
                    visit_type="Walk-in",
                    notes="Initial registration visit",
                    created_at=patient.created_at,
                )
                db.add(visit)
                visits.append(visit)
            db.flush()

            for index, status in enumerate(DUMMY_ORDER_STATUSES, start=1):
                db.add(
                    Order(
                        lab_id=1,
                        order_code=f"ORD-{index:04d}",
                        report_code=f"LP-R-{today.year}-{index:06d}",
                        patient_id=patients[index - 1].id,
                        visit_id=visits[index - 1].id,
                        status=status,
                        created_at=patients[index - 1].created_at,
                    )
                )

            db.commit()
            ensure_stage1_bootstrap(db)
            print(
                f"Seeded {len(DUMMY_PATIENTS)} patients, {len(visits)} visits, "
                f"{len(DUMMY_ORDER_STATUSES)} orders, and full test catalogue."
            )
            return

        print("Existing patient records preserved. Catalogue, doctors, and report codes verified.")


if __name__ == "__main__":
    seed()
