"""Authentication, password hashing, JWT tokens, RBAC dependencies, and audit logging."""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import BACKEND_DIR, get_db
from .models import AuditLog, StaffUser

SECRET_KEY_PATH = BACKEND_DIR / ".secret_key"
TOKEN_ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 12

bearer_scheme = HTTPBearer(auto_error=False)


def _get_secret_key() -> str:
    env_key = os.getenv("LABPULSE_SECRET_KEY")
    if env_key:
        return env_key
    if SECRET_KEY_PATH.exists():
        stored = SECRET_KEY_PATH.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_urlsafe(48)
    SECRET_KEY_PATH.write_text(generated, encoding="utf-8")
    return generated


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored scrypt password hash."""
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user: StaffUser) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "lab_id": user.lab_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_EXPIRE_HOURS)).timestamp()),
    }
    return jwt.encode(payload, _get_secret_key(), algorithm=TOKEN_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, _get_secret_key(), algorithms=[TOKEN_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please sign in again.",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> StaffUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    user = db.get(StaffUser, int(sub))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Staff account is inactive or no longer exists.",
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[StaffUser], StaffUser]:
    """Dependency enforcing backend Role-Based Access Control."""

    def _dependency(current_user: StaffUser = Depends(get_current_user)) -> StaffUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for role '{current_user.role}'.",
            )
        return current_user

    return _dependency


def record_audit_log(
    db: Session,
    *,
    user: Optional[StaffUser],
    action: str,
    entity_type: str,
    entity_id: Optional[str],
    summary: str,
    lab_id: int = 1,
) -> None:
    """Persist an operational audit log entry without exposing sensitive clinical data."""
    db.add(
        AuditLog(
            lab_id=user.lab_id if user else lab_id,
            staff_user_id=user.id if user else None,
            staff_name=user.full_name if user else "System",
            staff_role=user.role if user else "system",
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            summary=summary[:500],
            created_at=datetime.now(),
        )
    )
