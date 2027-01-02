"""Laboratory branding settings, database backup, and audit log routes."""

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import engine, get_db
from ..db_migrations import BACKUP_DIR, create_sqlite_backup
from ..models import AuditLog, LabSetting, StaffUser
from ..pdf_report import build_lab_report_pdf
from ..schemas import (
    AuditLogRead,
    BackupFileItem,
    BackupResponse,
    LabSettingPublic,
    LabSettingRead,
    LabSettingUpdate,
)
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_or_create_lab_setting(db: Session, lab_id: int = 1) -> LabSetting:
    setting = db.get(LabSetting, lab_id)
    if setting is None:
        setting = LabSetting(
            id=lab_id,
            lab_code=f"LAB-{lab_id:04d}",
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
            report_accent_color="#0f766e",
            report_header_style="classic",
            letterhead_top_margin_mm=14.0,
            show_qr_code_on_report=True,
            show_specimen_on_report=True,
            public_base_url=None,
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


@router.get("/public", response_model=LabSettingPublic)
def get_public_lab_branding(db: Session = Depends(get_db)):
    """Return non-sensitive lab name, tagline, and logo for the staff login screen."""
    setting = _get_or_create_lab_setting(db, 1)
    return LabSettingPublic.model_validate(setting)


@router.get("", response_model=LabSettingRead)
def get_lab_settings(
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    setting = _get_or_create_lab_setting(db, current_user.lab_id)
    return LabSettingRead.model_validate(setting)


@router.patch("", response_model=LabSettingRead)
def update_lab_settings(
    payload: LabSettingUpdate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    setting = _get_or_create_lab_setting(db, current_user.lab_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(setting, field, value)
    setting.updated_at = datetime.now()

    record_audit_log(
        db,
        user=current_user,
        action="settings.update",
        entity_type="lab_setting",
        entity_id=setting.lab_code,
        summary=(
            f"Updated laboratory profile & branding ({setting.lab_name or 'Blank'})."
            + (
                f" Signatory: {setting.default_signatory_name}."
                if setting.default_signatory_name
                else ""
            )
        ),
    )
    db.commit()
    db.refresh(setting)
    return LabSettingRead.model_validate(setting)


@router.get("/preview-report")
def preview_branding_report_pdf(
    current_user: StaffUser = Depends(require_roles("administrator", "approver")),
    db: Session = Depends(get_db),
):
    """Generate a live PDF preview reflecting the laboratory's current branding & signatory."""
    lab = _get_or_create_lab_setting(db, current_user.lab_id)
    now = datetime.now().isoformat()
    snapshot = {
        "report_code": "PREVIEW-000001",
        "qr_url": (
            f"{(lab.public_base_url or 'http://127.0.0.1:5173').strip().rstrip('/')}/r/preview-sample-token"
        ),
        "generated_at": now,
        "approved_at": None,
        "approved_by_name": lab.default_signatory_name,
        "approved_by_qualification": lab.default_signatory_qualification,
        "approved_by_designation": lab.default_signatory_designation,
        "lab": {
            "lab_name": lab.lab_name,
            "tagline": lab.tagline,
            "address": lab.address,
            "city": lab.city,
            "state": lab.state,
            "pin_code": lab.pin_code,
            "phone": lab.phone,
            "email": lab.email,
            "website": lab.website,
            "registration_number": lab.registration_number,
            "accreditation_info": lab.accreditation_info,
            "logo_data_url": lab.logo_data_url,
            "report_header_note": lab.report_header_note,
            "report_footer_note": lab.report_footer_note,
            "report_disclaimer": lab.report_disclaimer,
            "default_signatory_name": lab.default_signatory_name,
            "default_signatory_qualification": lab.default_signatory_qualification,
            "default_signatory_designation": lab.default_signatory_designation,
            "default_signatory_reg_no": lab.default_signatory_reg_no,
            "default_signatory_signature_data_url": lab.default_signatory_signature_data_url,
            "show_patient_phone_on_report": lab.show_patient_phone_on_report,
            "report_accent_color": lab.report_accent_color or "#0f766e",
            "report_header_style": lab.report_header_style or "classic",
            "letterhead_top_margin_mm": lab.letterhead_top_margin_mm or 14.0,
            "show_qr_code_on_report": lab.show_qr_code_on_report,
            "show_specimen_on_report": lab.show_specimen_on_report,
            "public_base_url": lab.public_base_url,
        },
        "patient": {
            "code": "P-PREVIEW",
            "name": "Sample Layout Preview",
            "gender": "—",
            "age": None,
            "phone": "—",
        },
        "order": {
            "order_code": "ORD-PREVIEW",
            "referring_doctor": "—",
            "sample_codes": ["SAMPLE-PREVIEW"],
            "collection_date": now,
            "received_date": now,
        },
        "parameters": [
            {
                "department": "HAEMATOLOGY",
                "test_name": "Complete Blood Count (CBC) — Layout Preview",
                "parameter_name": "Haemoglobin (Hb)",
                "value_numeric": 14.5,
                "flag": "normal",
                "unit": "g/dL",
                "reference_text": "13 - 17 (Example)",
            },
            {
                "department": "HAEMATOLOGY",
                "test_name": "Complete Blood Count (CBC) — Layout Preview",
                "parameter_name": "Total Leucocyte Count (TLC)",
                "value_numeric": None,
                "flag": None,
                "unit": "/cumm",
                "reference_text": None,
            },
        ],
    }
    pdf_bytes = build_lab_report_pdf(snapshot, is_draft=True)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="branding_preview.pdf"'},
    )


@router.get("/backups", response_model=list[BackupFileItem])
def list_backups(current_user: StaffUser = Depends(require_roles("administrator"))):
    if not BACKUP_DIR.exists():
        return []
    files = sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        BackupFileItem(
            filename=f.name,
            size_bytes=f.stat().st_size,
            created_at=datetime.fromtimestamp(f.stat().st_mtime),
        )
        for f in files[:25]
    ]


@router.post("/backup", response_model=BackupResponse)
def trigger_database_backup(
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    db_file = engine.url.database
    if not engine.url.drivername.startswith("sqlite") or not db_file or db_file == ":memory:":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local file backup is only available for file-backed SQLite databases.",
        )
    db_path = Path(db_file)
    if not db_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="SQLite database file not found.",
        )

    backup_path = create_sqlite_backup(db_path, reason="manual")
    record_audit_log(
        db,
        user=current_user,
        action="database.backup",
        entity_type="database",
        entity_id=backup_path.name,
        summary=f"Created manual database backup {backup_path.name}.",
    )
    db.commit()
    return BackupResponse(
        filename=backup_path.name,
        size_bytes=backup_path.stat().st_size,
        message=f"Backup created: {backup_path.name}",
    )


@router.get("/audit-logs", response_model=list[AuditLogRead])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: StaffUser = Depends(require_roles("administrator", "approver")),
    db: Session = Depends(get_db),
):
    logs = db.scalars(
        select(AuditLog)
        .where(AuditLog.lab_id == current_user.lab_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [AuditLogRead.model_validate(item) for item in logs]
