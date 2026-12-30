"""Staff account management routes (Administrator only)."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import StaffUser
from ..schemas import (
    StaffPasswordReset,
    StaffUserCreate,
    StaffUserRead,
    StaffUserUpdate,
)
from ..security import hash_password, record_audit_log, require_roles

router = APIRouter(prefix="/api/staff", tags=["staff"])


def _next_staff_code(db: Session) -> str:
    codes = db.scalars(select(StaffUser.staff_code)).all()
    max_num = 0
    for code in codes:
        if code and code.startswith("STF-"):
            suffix = code.split("-", 1)[1]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"STF-{max_num + 1:04d}"


@router.get("", response_model=list[StaffUserRead])
def list_staff(
    q: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(StaffUser)
        .where(StaffUser.lab_id == current_user.lab_id)
        .order_by(StaffUser.id.asc())
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                StaffUser.staff_code.ilike(pattern),
                StaffUser.username.ilike(pattern),
                StaffUser.full_name.ilike(pattern),
                StaffUser.designation.ilike(pattern),
            )
        )
    if role and role != "all":
        stmt = stmt.where(StaffUser.role == role)
    users = db.scalars(stmt).all()
    return [StaffUserRead.model_validate(u) for u in users]


@router.post("", response_model=StaffUserRead, status_code=status.HTTP_201_CREATED)
def create_staff(
    payload: StaffUserCreate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(StaffUser).where(func.lower(StaffUser.username) == payload.username)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{payload.username}' is already taken.",
        )

    now = datetime.now()
    staff = StaffUser(
        lab_id=current_user.lab_id,
        staff_code=_next_staff_code(db),
        username=payload.username,
        full_name=payload.full_name,
        role=payload.role,
        designation=payload.designation,
        qualification=payload.qualification,
        phone=payload.phone,
        email=payload.email,
        password_hash=hash_password(payload.password),
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(staff)
    db.flush()

    record_audit_log(
        db,
        user=current_user,
        action="staff.create",
        entity_type="staff_user",
        entity_id=staff.staff_code,
        summary=f"Created staff account {staff.username} ({staff.role}).",
    )
    db.commit()
    db.refresh(staff)
    return StaffUserRead.model_validate(staff)


@router.patch("/{staff_id}", response_model=StaffUserRead)
def update_staff(
    staff_id: int,
    payload: StaffUserUpdate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    staff = db.get(StaffUser, staff_id)
    if staff is None or staff.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff user not found.")

    if staff.id == current_user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own active administrator account.",
        )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(staff, field, value)
    staff.updated_at = datetime.now()

    record_audit_log(
        db,
        user=current_user,
        action="staff.update",
        entity_type="staff_user",
        entity_id=staff.staff_code,
        summary=f"Updated staff account {staff.username} (role={staff.role}, active={staff.is_active}).",
    )
    db.commit()
    db.refresh(staff)
    return StaffUserRead.model_validate(staff)


@router.post("/{staff_id}/reset-password")
def reset_staff_password(
    staff_id: int,
    payload: StaffPasswordReset,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    staff = db.get(StaffUser, staff_id)
    if staff is None or staff.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff user not found.")

    staff.password_hash = hash_password(payload.new_password)
    staff.updated_at = datetime.now()
    record_audit_log(
        db,
        user=current_user,
        action="staff.password_reset",
        entity_type="staff_user",
        entity_id=staff.staff_code,
        summary=f"Reset password for {staff.username}.",
    )
    db.commit()
    return {"message": f"Password updated for {staff.username}."}
