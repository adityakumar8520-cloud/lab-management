"""Public read-only online report viewer & verification API (unique QR token per report)."""

import json
import secrets
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import GeneratedReport, Order, PhoneUploadSession
from ..pdf_report import build_lab_report_pdf

router = APIRouter(prefix="/api/public/reports", tags=["public-reports"])
uploads_router = APIRouter(prefix="/api/public/uploads", tags=["public-uploads"])


def generate_share_token() -> str:
    """Create a cryptographically unique, URL-safe token for each patient report."""
    return secrets.token_urlsafe(24)


def build_qr_url(share_token: str | None, public_base_url: str | None = None) -> str | None:
    if not share_token:
        return None
    base = (public_base_url or "http://127.0.0.1:5173").strip().rstrip("/")
    return f"{base}/r/{share_token}"


def _load_report_by_token(token: str, db: Session) -> tuple[GeneratedReport, dict]:
    if not token or len(token) < 12:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report link is invalid or expired.",
        )
    report = db.scalar(
        select(GeneratedReport).where(GeneratedReport.share_token == token)
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verified report not found for this QR code.",
        )
    snapshot = json.loads(report.snapshot_json)
    return report, snapshot


@router.get("/{token}")
def get_public_report(token: str, db: Session = Depends(get_db)):
    """Return a safe read-only verified report view for QR code scanning."""
    report, snapshot = _load_report_by_token(token, db)
    lab = snapshot.get("lab", {})
    patient = snapshot.get("patient", {})
    order = snapshot.get("order", {})
    show_phone = bool(lab.get("show_patient_phone_on_report", True))
    show_specimen = bool(lab.get("show_specimen_on_report", True))

    return {
        "verified": True,
        "report_code": report.report_code,
        "version": report.version,
        "share_token": report.share_token,
        "generated_at": snapshot.get("generated_at"),
        "approved_at": snapshot.get("approved_at"),
        "approved_by_name": snapshot.get("approved_by_name"),
        "approved_by_qualification": snapshot.get("approved_by_qualification"),
        "approved_by_designation": snapshot.get("approved_by_designation"),
        "lab": {
            "lab_name": lab.get("lab_name") or "",
            "tagline": lab.get("tagline"),
            "address": lab.get("address"),
            "city": lab.get("city"),
            "state": lab.get("state"),
            "pin_code": lab.get("pin_code"),
            "phone": lab.get("phone"),
            "email": lab.get("email"),
            "website": lab.get("website"),
            "registration_number": lab.get("registration_number"),
            "accreditation_info": lab.get("accreditation_info"),
            "logo_data_url": lab.get("logo_data_url"),
            "report_accent_color": lab.get("report_accent_color") or "#0f766e",
            "report_disclaimer": lab.get("report_disclaimer"),
            "report_footer_note": lab.get("report_footer_note"),
        },
        "patient": {
            "code": patient.get("code"),
            "name": patient.get("name"),
            "age": patient.get("age"),
            "gender": patient.get("gender"),
            "phone": patient.get("phone") if show_phone else None,
        },
        "order": {
            "order_code": order.get("order_code"),
            "referring_doctor": order.get("referring_doctor"),
            "sample_codes": order.get("sample_codes") if show_specimen else [],
            "collection_date": order.get("collection_date") if show_specimen else None,
        },
        "parameters": snapshot.get("parameters", []),
    }


@router.get("/{token}/pdf")
def download_public_report_pdf(token: str, db: Session = Depends(get_db)):
    """Download the official PDF report linked to the scanned QR code."""
    report, snapshot = _load_report_by_token(token, db)
    if report.share_token and not snapshot.get("qr_url"):
        lab = snapshot.get("lab", {})
        snapshot["qr_url"] = build_qr_url(report.share_token, lab.get("public_base_url"))
    pdf_bytes = build_lab_report_pdf(snapshot, is_draft=False)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{report.pdf_filename}"',
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------------------------
# Public Phone Camera Upload (short-lived QR/link session created from laptop)
# ---------------------------------------------------------------------------


class PublicPhoneUploadPayload(BaseModel):
    filename: str = "phone_capture.jpg"
    content_type: str | None = None
    image_data_url: str


def _load_valid_phone_session(token: str, db: Session) -> PhoneUploadSession:
    if not token or len(token) < 12:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invalid upload link."
        )
    session = db.scalar(
        select(PhoneUploadSession).where(PhoneUploadSession.token == token)
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Upload link not found."
        )
    if session.status == "pending" and session.expires_at < datetime.now():
        session.status = "expired"
        db.commit()
    return session


@uploads_router.get("/{token}")
def get_public_phone_upload_info(token: str, db: Session = Depends(get_db)):
    """Return safe order details for the mobile phone camera upload page."""
    session = _load_valid_phone_session(token, db)
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.patient), joinedload(Order.items))
        .where(Order.id == session.order_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    return {
        "token": session.token,
        "status": session.status,
        "expires_at": session.expires_at.isoformat(),
        "order_code": order.order_code,
        "patient_name": order.patient.full_name,
        "tests": [i.test_name_snapshot for i in order.items],
    }


@uploads_router.post("/{token}", status_code=status.HTTP_201_CREATED)
def submit_public_phone_upload(
    token: str,
    payload: PublicPhoneUploadPayload,
    db: Session = Depends(get_db),
):
    """Receive photo from technician's phone, auto-seed results into DB & run AI double-check."""
    from .results import process_source_image_upload

    session = _load_valid_phone_session(token, db)
    if session.status == "expired":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This phone upload link has expired. Please generate a new QR code on your laptop.",
        )
    if session.status == "uploaded":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A photo has already been uploaded using this link.",
        )

    order = db.scalar(
        select(Order)
        .options(joinedload(Order.patient), joinedload(Order.items))
        .where(Order.id == session.order_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")

    upload, seeded_names = process_source_image_upload(
        db,
        order,
        filename=payload.filename,
        content_type=payload.content_type,
        image_data_url=payload.image_data_url,
        actor_id=session.created_by_id,
        actor_name=f"{session.created_by_name} (Phone QR)",
        actor_role="technician",
        source_label="phone",
    )
    session.status = "uploaded"
    session.upload_id = upload.id
    db.commit()

    return {
        "ok": True,
        "order_code": order.order_code,
        "upload_id": upload.id,
        "extraction_status": upload.extraction_status,
        "verification_mode": upload.verification_mode,
        "auto_seeded_count": len(seeded_names),
        "auto_seeded_parameters": seeded_names,
        "message": upload.notes,
    }
