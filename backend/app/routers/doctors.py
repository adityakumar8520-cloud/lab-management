"""Referring doctor directory routes."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Doctor, StaffUser
from ..schemas import DoctorCreate, DoctorRead, DoctorUpdate
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/doctors", tags=["doctors"])


def _next_doctor_code(db: Session) -> str:
    codes = db.scalars(select(Doctor.doctor_code)).all()
    max_num = 0
    for code in codes:
        if code and code.startswith("DOC-"):
            suffix = code.split("-", 1)[1]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"DOC-{max_num + 1:04d}"


@router.get("", response_model=list[DoctorRead])
def list_doctors(
    q: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Doctor)
        .where(Doctor.lab_id == current_user.lab_id)
        .order_by(Doctor.full_name.asc())
    )
    if active_only:
        stmt = stmt.where(Doctor.is_active.is_(True))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Doctor.doctor_code.ilike(pattern),
                Doctor.full_name.ilike(pattern),
                Doctor.specialization.ilike(pattern),
                Doctor.clinic_name.ilike(pattern),
                Doctor.phone.ilike(pattern),
            )
        )
    doctors = db.scalars(stmt).all()
    return [DoctorRead.model_validate(d) for d in doctors]


@router.post("", response_model=DoctorRead, status_code=status.HTTP_201_CREATED)
def create_doctor(
    payload: DoctorCreate,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    normalized = payload.full_name.lower()
    existing = db.scalar(
        select(Doctor).where(
            Doctor.lab_id == current_user.lab_id,
            func.lower(Doctor.full_name) == normalized,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Doctor '{existing.full_name}' already exists ({existing.doctor_code}).",
        )

    now = datetime.now()
    doctor = Doctor(
        lab_id=current_user.lab_id,
        doctor_code=_next_doctor_code(db),
        full_name=payload.full_name,
        specialization=payload.specialization,
        qualification=payload.qualification,
        clinic_name=payload.clinic_name,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(doctor)
    db.flush()

    record_audit_log(
        db,
        user=current_user,
        action="doctor.create",
        entity_type="doctor",
        entity_id=doctor.doctor_code,
        summary=f"Added referring doctor {doctor.full_name}.",
    )
    db.commit()
    db.refresh(doctor)
    return DoctorRead.model_validate(doctor)


@router.patch("/{doctor_id}", response_model=DoctorRead)
def update_doctor(
    doctor_id: int,
    payload: DoctorUpdate,
    current_user: StaffUser = Depends(require_roles("administrator", "receptionist")),
    db: Session = Depends(get_db),
):
    doctor = db.get(Doctor, doctor_id)
    if doctor is None or doctor.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(doctor, field, value)
    doctor.updated_at = datetime.now()

    record_audit_log(
        db,
        user=current_user,
        action="doctor.update",
        entity_type="doctor",
        entity_id=doctor.doctor_code,
        summary=f"Updated referring doctor {doctor.full_name}.",
    )
    db.commit()
    db.refresh(doctor)
    return DoctorRead.model_validate(doctor)
