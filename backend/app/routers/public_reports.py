"""Public read-only online report viewer & verification API (unique QR token per report)."""

import json
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import GeneratedReport
from ..pdf_report import build_lab_report_pdf

router = APIRouter(prefix="/api/public/reports", tags=["public-reports"])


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
