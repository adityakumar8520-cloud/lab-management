"""Authentication routes for laboratory staff."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import StaffUser
from ..schemas import LoginRequest, LoginResponse, StaffUserRead
from ..security import (
    create_access_token,
    get_current_user,
    record_audit_log,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    user = db.scalar(
        select(StaffUser).where(func.lower(StaffUser.username) == username)
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This staff account has been deactivated. Contact an administrator.",
        )

    user.last_login_at = datetime.now()
    record_audit_log(
        db,
        user=user,
        action="staff.login",
        entity_type="staff_user",
        entity_id=user.staff_code,
        summary=f"{user.full_name} signed in ({user.role}).",
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return LoginResponse(access_token=token, user=StaffUserRead.model_validate(user))


@router.get("/me", response_model=StaffUserRead)
def get_me(current_user: StaffUser = Depends(get_current_user)):
    return StaffUserRead.model_validate(current_user)
