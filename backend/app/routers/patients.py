"""Patient registration, search, duplicate detection, and visit history routes."""

from datetime import date, datetime, time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    Doctor,
    GeneratedReport,
    Order,
    OrderItem,
    Patient,
    PatientVisit,
    Payment,
    PhoneUploadSession,
    ReportSourceUpload,
    ResultAuditEntry,
    ResultEntry,
    Sample,
    SampleEvent,
    SampleOrderItem,
    StaffUser,
)
from ..schemas import (
    PatientCreate,
    PatientDetail,
    PatientDuplicateCheckRequest,
    PatientDuplicateCheckResponse,
    PatientDuplicateMatch,
    PatientListResponse,
    PatientOrderSummary,
    PatientSummary,
    PatientUpdate,
    PatientVisitCreate,
    PatientVisitRead,
)
from ..security import get_current_user, record_audit_log, require_roles
from .orders import create_order_for_visit

router = APIRouter(prefix="/api/patients", tags=["patients"])


def _calculate_age(dob: Optional[date], age_years: Optional[int]) -> Optional[int]:
    if dob is not None:
        today = date.today()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return age_years


def _next_code(db: Session, model, column, prefix: str) -> str:
    """Generate the next sequential human-readable code (e.g. P-0001, VIS-0001)."""
    existing_codes = db.scalars(select(column)).all()
    max_num = 0
    for code in existing_codes:
        if code and code.startswith(f"{prefix}-"):
            suffix = code.split("-", 1)[1]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"{prefix}-{max_num + 1:04d}"


def _find_duplicates(
    db: Session,
    lab_id: int,
    full_name: str,
    phone: str,
    date_of_birth: Optional[date] = None,
    gender: Optional[str] = None,
) -> list[PatientDuplicateMatch]:
    clean_digits = "".join(ch for ch in phone if ch.isdigit())
    normalized_name = " ".join(full_name.lower().split())

    candidates = db.scalars(
        select(Patient).where(
            Patient.lab_id == lab_id,
            or_(
                Patient.phone == clean_digits,
                func.lower(Patient.full_name) == normalized_name,
            ),
        )
    ).all()

    matches: list[PatientDuplicateMatch] = []
    for patient in candidates:
        reasons: list[str] = []
        if clean_digits and patient.phone == clean_digits:
            reasons.append("Same phone number")
        if " ".join(patient.full_name.lower().split()) == normalized_name:
            if date_of_birth and patient.date_of_birth == date_of_birth:
                reasons.append("Same name & date of birth")
            elif gender and patient.gender == gender:
                reasons.append("Same name & gender")
            else:
                reasons.append("Same full name")

        matches.append(
            PatientDuplicateMatch(
                id=patient.id,
                patient_code=patient.patient_code,
                full_name=patient.full_name,
                phone=patient.phone,
                gender=patient.gender,
                date_of_birth=patient.date_of_birth,
                age_years=_calculate_age(patient.date_of_birth, patient.age_years),
                match_reason=", ".join(reasons),
            )
        )
    return matches


def _resolve_doctor(
    db: Session,
    lab_id: int,
    doctor_id: Optional[int],
    referring_doctor: Optional[str],
) -> tuple[Optional[int], Optional[str]]:
    if doctor_id is not None:
        doc = db.get(Doctor, doctor_id)
        if doc is None or doc.lab_id != lab_id or not doc.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected referring doctor is invalid or inactive.",
            )
        return doc.id, doc.full_name
    return None, referring_doctor


def _to_summary(patient: Patient) -> PatientSummary:
    last_visit = patient.visits[0].visit_date if patient.visits else None
    return PatientSummary(
        id=patient.id,
        patient_code=patient.patient_code,
        full_name=patient.full_name,
        date_of_birth=patient.date_of_birth,
        age_years=patient.age_years,
        display_age=_calculate_age(patient.date_of_birth, patient.age_years),
        gender=patient.gender,
        phone=patient.phone,
        address=patient.address,
        email=patient.email,
        doctor_id=patient.doctor_id,
        referring_doctor=patient.referring_doctor,
        created_at=patient.created_at,
        visit_count=len(patient.visits),
        order_count=len(patient.orders),
        last_visit_at=last_visit,
    )


@router.get("", response_model=PatientListResponse)
def list_patients(
    q: Optional[str] = Query(default=None, description="Search by ID, name, phone, email, or doctor"),
    gender: Optional[str] = Query(default=None),
    registered_today: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Patient)
        .options(selectinload(Patient.visits), selectinload(Patient.orders))
        .where(Patient.lab_id == current_user.lab_id)
        .order_by(Patient.created_at.desc(), Patient.id.desc())
    )
    count_stmt = (
        select(func.count())
        .select_from(Patient)
        .where(Patient.lab_id == current_user.lab_id)
    )

    filters = []
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
                Patient.phone.ilike(pattern),
                Patient.email.ilike(pattern),
                Patient.referring_doctor.ilike(pattern),
            )
        )
    if gender and gender.strip() and gender.lower() != "all":
        filters.append(Patient.gender == gender.strip())
    if registered_today:
        start_of_today = datetime.combine(date.today(), time.min)
        filters.append(Patient.created_at >= start_of_today)

    for condition in filters:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.scalar(count_stmt) or 0
    patients = db.scalars(stmt.offset(offset).limit(limit)).all()
    return PatientListResponse(items=[_to_summary(p) for p in patients], total=total)


@router.post("/check-duplicate", response_model=PatientDuplicateCheckResponse)
def check_duplicate_patient(
    payload: PatientDuplicateCheckRequest,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    matches = _find_duplicates(
        db=db,
        lab_id=current_user.lab_id,
        full_name=payload.full_name,
        phone=payload.phone,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
    )
    return PatientDuplicateCheckResponse(
        has_potential_duplicates=len(matches) > 0,
        matches=matches,
    )


@router.post("", response_model=PatientDetail, status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientCreate,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    if not payload.allow_duplicate:
        matches = _find_duplicates(
            db=db,
            lab_id=current_user.lab_id,
            full_name=payload.full_name,
            phone=payload.phone,
            date_of_birth=payload.date_of_birth,
            gender=payload.gender,
        )
        if matches:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "A matching patient already exists. Record a new visit instead, or confirm to register a separate patient.",
                    "matches": [m.model_dump(mode="json") for m in matches],
                },
            )

    resolved_doc_id, resolved_doc_name = _resolve_doctor(
        db, current_user.lab_id, payload.doctor_id, payload.referring_doctor
    )

    computed_age = _calculate_age(payload.date_of_birth, payload.age_years)
    now = datetime.now()
    patient = Patient(
        lab_id=current_user.lab_id,
        patient_code=_next_code(db, Patient, Patient.patient_code, "P"),
        full_name=payload.full_name,
        date_of_birth=payload.date_of_birth,
        age_years=computed_age,
        gender=payload.gender,
        phone=payload.phone,
        address=payload.address,
        email=payload.email,
        doctor_id=resolved_doc_id,
        referring_doctor=resolved_doc_name,
        created_at=now,
        updated_at=now,
    )
    db.add(patient)
    db.flush()

    if payload.create_initial_visit:
        visit = PatientVisit(
            lab_id=current_user.lab_id,
            visit_code=_next_code(db, PatientVisit, PatientVisit.visit_code, "VIS"),
            patient_id=patient.id,
            doctor_id=resolved_doc_id,
            visit_date=now,
            referring_doctor=resolved_doc_name,
            visit_type=payload.visit_type,
            notes=payload.visit_notes,
            created_at=now,
        )
        db.add(visit)
        db.flush()

        if payload.test_ids:
            create_order_for_visit(
                db,
                lab_id=current_user.lab_id,
                patient_id=patient.id,
                visit_id=visit.id,
                doctor_id=resolved_doc_id,
                test_ids=payload.test_ids,
            )

    record_audit_log(
        db,
        user=current_user,
        action="patient.create",
        entity_type="patient",
        entity_id=patient.patient_code,
        summary=f"Registered patient {patient.patient_code} with {len(payload.test_ids)} test(s).",
    )
    db.commit()
    return get_patient_detail(patient.id, current_user=current_user, db=db)


@router.get("/{patient_id}", response_model=PatientDetail)
def get_patient_detail(
    patient_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient = db.scalar(
        select(Patient)
        .options(
            selectinload(Patient.visits),
            selectinload(Patient.orders).selectinload(Order.items),
        )
        .where(Patient.id == patient_id, Patient.lab_id == current_user.lab_id)
    )
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    summary = _to_summary(patient)
    order_summaries = [
        PatientOrderSummary(
            id=o.id,
            order_code=o.order_code,
            report_code=o.report_code,
            visit_id=o.visit_id,
            status=o.status,
            total_amount=float(o.total_amount or 0.0),
            paid_amount=float(o.paid_amount or 0.0),
            payment_status=o.payment_status or "unpaid",
            test_names=[i.test_name_snapshot for i in o.items],
            created_at=o.created_at,
        )
        for o in patient.orders
    ]
    return PatientDetail(
        **summary.model_dump(),
        updated_at=patient.updated_at,
        visits=[PatientVisitRead.model_validate(v) for v in patient.visits],
        orders=order_summaries,
    )


@router.patch("/{patient_id}", response_model=PatientDetail)
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    patient = db.get(Patient, patient_id)
    if patient is None or patient.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(patient, field, value)

    if patient.date_of_birth is None and patient.age_years is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Patient must have either date of birth or age in years.",
        )

    if "date_of_birth" in updates and patient.date_of_birth is not None:
        patient.age_years = _calculate_age(patient.date_of_birth, patient.age_years)

    patient.updated_at = datetime.now()
    record_audit_log(
        db,
        user=current_user,
        action="patient.update",
        entity_type="patient",
        entity_id=patient.patient_code,
        summary=f"Updated patient record {patient.patient_code}.",
    )
    db.commit()
    return get_patient_detail(patient.id, current_user=current_user, db=db)


@router.post("/{patient_id}/visits", response_model=PatientVisitRead, status_code=status.HTTP_201_CREATED)
def create_patient_visit(
    patient_id: int,
    payload: PatientVisitCreate,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    patient = db.get(Patient, patient_id)
    if patient is None or patient.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found")

    resolved_doc_id, resolved_doc_name = _resolve_doctor(
        db,
        current_user.lab_id,
        payload.doctor_id,
        payload.referring_doctor,
    )

    now = datetime.now()
    visit = PatientVisit(
        lab_id=current_user.lab_id,
        visit_code=_next_code(db, PatientVisit, PatientVisit.visit_code, "VIS"),
        patient_id=patient.id,
        doctor_id=resolved_doc_id,
        visit_date=now,
        referring_doctor=resolved_doc_name
        or ("Walk-in / Self-referred" if payload.doctor_id is None else patient.referring_doctor),
        visit_type=payload.visit_type,
        notes=payload.notes,
        created_at=now,
    )
    if resolved_doc_id is not None:
        patient.doctor_id = resolved_doc_id
        patient.referring_doctor = resolved_doc_name
    elif payload.referring_doctor:
        patient.referring_doctor = payload.referring_doctor
    patient.updated_at = now
    db.add(visit)
    db.flush()

    created_order = None
    if payload.test_ids:
        created_order = create_order_for_visit(
            db,
            lab_id=current_user.lab_id,
            patient_id=patient.id,
            visit_id=visit.id,
            doctor_id=resolved_doc_id,
            test_ids=payload.test_ids,
        )

    record_audit_log(
        db,
        user=current_user,
        action="visit.create",
        entity_type="patient_visit",
        entity_id=visit.visit_code,
        summary=f"Recorded {visit.visit_type} visit {visit.visit_code} for {patient.patient_code} with {len(payload.test_ids)} test(s).",
    )
    db.commit()
    db.refresh(visit)
    result = PatientVisitRead.model_validate(visit)
    if created_order is not None:
        result.order_code = created_order.order_code
        result.report_code = created_order.report_code
        result.total_amount = float(created_order.total_amount or 0.0)
    return result


@router.delete("/{patient_id}")
def delete_patient(
    patient_id: int,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    """Permanently delete a patient and all associated visits, orders, samples, and reports (admin only)."""
    patient = db.get(Patient, patient_id)
    if patient is None or patient.lab_id != current_user.lab_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found."
        )

    patient_code = patient.patient_code
    patient_name = patient.full_name

    order_ids = list(
        db.scalars(select(Order.id).where(Order.patient_id == patient.id)).all()
    )
    if order_ids:
        sample_ids = list(
            db.scalars(select(Sample.id).where(Sample.order_id.in_(order_ids))).all()
        )
        if sample_ids:
            db.execute(delete(SampleEvent).where(SampleEvent.sample_id.in_(sample_ids)))
            db.execute(delete(SampleOrderItem).where(SampleOrderItem.sample_id.in_(sample_ids)))
            db.execute(delete(Sample).where(Sample.id.in_(sample_ids)))

        db.execute(delete(PhoneUploadSession).where(PhoneUploadSession.order_id.in_(order_ids)))
        db.execute(delete(ReportSourceUpload).where(ReportSourceUpload.order_id.in_(order_ids)))
        db.execute(delete(GeneratedReport).where(GeneratedReport.order_id.in_(order_ids)))
        db.execute(delete(ResultAuditEntry).where(ResultAuditEntry.order_id.in_(order_ids)))
        db.execute(delete(ResultEntry).where(ResultEntry.order_id.in_(order_ids)))
        db.execute(delete(Payment).where(Payment.order_id.in_(order_ids)))
        db.execute(delete(OrderItem).where(OrderItem.order_id.in_(order_ids)))
        db.execute(delete(Order).where(Order.id.in_(order_ids)))

    db.execute(delete(PatientVisit).where(PatientVisit.patient_id == patient.id))
    db.delete(patient)

    record_audit_log(
        db,
        user=current_user,
        action="patient.delete",
        entity_type="patient",
        entity_id=patient_code,
        summary=(
            f"Deleted patient {patient_code} ({patient_name}) "
            f"and {len(order_ids)} associated order(s)."
        ),
    )
    db.commit()
    return {
        "ok": True,
        "deleted_patient_code": patient_code,
        "deleted_orders": len(order_ids),
    }
