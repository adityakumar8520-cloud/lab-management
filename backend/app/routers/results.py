"""Phase 3: Result Entry, Flagging, Approval Workflow & PDF Report Generation router."""

from __future__ import annotations

import base64
import json
from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import (
    GeneratedReport,
    LabSetting,
    Order,
    OrderItem,
    Patient,
    PatientVisit,
    PhoneUploadSession,
    ReferenceInterval,
    ReportSourceUpload,
    ResultAuditEntry,
    ResultEntry,
    Sample,
    StaffUser,
    Test,
    TestParameter,
)
from ..ocr_verify import (
    extract_results_from_image,
    validate_and_encode_image,
    verify_results_against_image,
)
from ..pdf_report import build_lab_report_pdf
from .public_reports import build_qr_url, generate_share_token
from ..schemas import (
    ApproveReportRequest,
    GeneratedReportMeta,
    ResultAuditItem,
    ResultOrderSheet,
    ResultParameterRow,
    ResultQueueItem,
    ResultQueueResponse,
    SaveResultsRequest,
)
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/results", tags=["results"])


def _patient_age_years(patient: Patient) -> Optional[int]:
    if patient.date_of_birth:
        today = date.today()
        return (
            today.year
            - patient.date_of_birth.year
            - ((today.month, today.day) < (patient.date_of_birth.month, patient.date_of_birth.day))
        )
    return patient.age_years


def _doctor_name(order: Order) -> str:
    if order.doctor is not None:
        return order.doctor.full_name
    if order.visit and order.visit.doctor is not None:
        return order.visit.doctor.full_name
    if order.visit and order.visit.referring_doctor:
        return order.visit.referring_doctor
    if order.patient and order.patient.referring_doctor:
        return order.patient.referring_doctor
    return "Walk-in / Self-referred"


def _pick_reference_interval(
    intervals: list[ReferenceInterval],
    patient_gender: str,
    patient_age: Optional[int],
) -> Optional[ReferenceInterval]:
    """Match active lab-configured interval by gender and age group (specificity order)."""
    active = [i for i in intervals if i.is_active]
    if not active:
        return None

    gender_norm = (patient_gender or "Any").strip().lower()
    candidates: list[tuple[int, ReferenceInterval]] = []
    for iv in active:
        iv_gender = (iv.gender or "Any").strip().lower()
        if iv_gender not in ("any", gender_norm):
            continue
        if patient_age is not None:
            if iv.age_min_years is not None and patient_age < iv.age_min_years:
                continue
            if iv.age_max_years is not None and patient_age > iv.age_max_years:
                continue
        score = 0
        if iv_gender == gender_norm:
            score += 2
        if iv.age_min_years is not None or iv.age_max_years is not None:
            score += 1
        candidates.append((score, iv))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _format_interval_text(iv: Optional[ReferenceInterval]) -> Optional[str]:
    if iv is None:
        return None
    if iv.text_interval and iv.text_interval.strip():
        return iv.text_interval.strip()
    if iv.lower_limit is not None and iv.upper_limit is not None:
        return f"{iv.lower_limit:g} - {iv.upper_limit:g}"
    if iv.lower_limit is not None:
        return f">= {iv.lower_limit:g}"
    if iv.upper_limit is not None:
        return f"<= {iv.upper_limit:g}"
    return None


def _compute_flag(
    *,
    result_type: str,
    value_numeric: Optional[float],
    value_text: Optional[str],
    interval: Optional[ReferenceInterval],
) -> Optional[str]:
    """Compute Low/Normal/High/Critical/Abnormal strictly from lab-configured intervals."""
    if value_numeric is None and (value_text is None or not value_text.strip()):
        return None

    if result_type == "numerical" and value_numeric is not None:
        if interval is None:
            return None
        if interval.critical_low is not None and value_numeric <= interval.critical_low:
            return "critical_low"
        if interval.critical_high is not None and value_numeric >= interval.critical_high:
            return "critical_high"
        if interval.lower_limit is not None and value_numeric < interval.lower_limit:
            return "low"
        if interval.upper_limit is not None and value_numeric > interval.upper_limit:
            return "high"
        if interval.lower_limit is not None or interval.upper_limit is not None:
            return "normal"
        return None

    if value_text and value_text.strip():
        txt = value_text.strip().lower()
        if interval and interval.text_interval:
            ref_low = interval.text_interval.strip().lower()
            if txt == ref_low:
                return "normal"
        if any(tok in txt for tok in ("positive", "reactive", "present", "detected")):
            if "non-reactive" in txt or "non reactive" in txt or "not detected" in txt:
                return "normal"
            return "abnormal"
        if any(tok in txt for tok in ("negative", "non-reactive", "non reactive", "absent", "nil", "normal", "not detected")):
            return "normal"
    return None


def _sample_summary(samples: list[Sample]) -> tuple[list[str], str, Optional[datetime], Optional[datetime]]:
    if not samples:
        return [], "not_generated", None, None
    codes = [s.sample_code for s in samples]
    statuses = [s.status for s in samples]
    if all(st == "completed" for st in statuses):
        overall = "completed"
    elif any(st == "in_processing" for st in statuses):
        overall = "in_processing"
    elif any(st == "received" for st in statuses):
        overall = "received"
    elif any(st == "collected" for st in statuses):
        overall = "collected"
    elif all(st == "rejected" for st in statuses):
        overall = "rejected"
    else:
        overall = "pending_collection"
    collected_dates = [s.collected_at for s in samples if s.collected_at]
    received_dates = [s.received_at for s in samples if s.received_at]
    return (
        codes,
        overall,
        min(collected_dates) if collected_dates else None,
        min(received_dates) if received_dates else None,
    )


def _build_parameter_rows(
    db: Session,
    order: Order,
) -> list[ResultParameterRow]:
    """Resolve dynamic parameters for all order items merged with saved ResultEntry rows."""
    patient_age = _patient_age_years(order.patient)
    existing_entries = db.scalars(
        select(ResultEntry).where(ResultEntry.order_id == order.id)
    ).all()
    entry_by_key: dict[tuple[int, str], ResultEntry] = {
        (e.test_id, e.parameter_code_snapshot): e for e in existing_entries
    }

    rows: list[ResultParameterRow] = []
    if order.items:
        test_ids = list({item.test_id for item in order.items})
        tests = db.scalars(
            select(Test)
            .options(selectinload(Test.parameters).selectinload(TestParameter.reference_intervals))
            .where(Test.id.in_(test_ids))
        ).all()
        test_map = {t.id: t for t in tests}

        for item in order.items:
            test = test_map.get(item.test_id)
            if test is None:
                continue
            enabled_params = [p for p in test.parameters if p.is_enabled]
            if not enabled_params:
                existing = entry_by_key.get((test.id, test.code))
                rows.append(
                    ResultParameterRow(
                        result_entry_id=existing.id if existing else None,
                        order_item_id=item.id,
                        test_id=test.id,
                        test_code=item.test_code_snapshot,
                        test_name=item.test_name_snapshot,
                        department=item.department_snapshot or test.department or "OTHER",
                        parameter_id=None,
                        parameter_code=test.code,
                        parameter_name=item.test_name_snapshot,
                        result_type="qualitative",
                        display_order=1,
                        value_numeric=existing.value_numeric if existing else None,
                        value_text=existing.value_text if existing else None,
                        flag=existing.flag if existing else None,
                        remarks=existing.remarks if existing else None,
                    )
                )
                continue

            for p in sorted(enabled_params, key=lambda x: (x.display_order, x.id)):
                iv = _pick_reference_interval(
                    p.reference_intervals, order.patient.gender, patient_age
                )
                existing = entry_by_key.get((test.id, p.parameter_code))
                ref_text = _format_interval_text(iv) or (
                    existing.reference_text_snapshot if existing else None
                )
                rows.append(
                    ResultParameterRow(
                        result_entry_id=existing.id if existing else None,
                        order_item_id=item.id,
                        test_id=test.id,
                        test_code=item.test_code_snapshot,
                        test_name=item.test_name_snapshot,
                        department=item.department_snapshot or test.department or "OTHER",
                        parameter_id=p.id,
                        parameter_code=p.parameter_code,
                        parameter_name=p.parameter_name,
                        group_name=p.group_name,
                        result_type=p.result_type,
                        unit=p.unit,
                        reference_text=ref_text,
                        lower_limit=iv.lower_limit if iv else (existing.lower_limit_snapshot if existing else None),
                        upper_limit=iv.upper_limit if iv else (existing.upper_limit_snapshot if existing else None),
                        critical_low=iv.critical_low if iv else None,
                        critical_high=iv.critical_high if iv else None,
                        has_verified_interval=iv is not None,
                        display_order=p.display_order,
                        value_numeric=existing.value_numeric if existing else None,
                        value_text=existing.value_text if existing else None,
                        flag=existing.flag if existing else None,
                        remarks=existing.remarks if existing else None,
                    )
                )
    return rows


def _load_order_full(db: Session, order_id: int, lab_id: int) -> Order:
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.patient),
            joinedload(Order.doctor),
            joinedload(Order.visit).joinedload(PatientVisit.doctor),
            selectinload(Order.items),
        )
        .where(Order.id == order_id, Order.lab_id == lab_id)
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


def _build_report_snapshot(
    db: Session,
    order: Order,
    approver: Optional[StaffUser],
) -> dict[str, Any]:
    lab = db.get(LabSetting, order.lab_id)
    samples = db.scalars(
        select(Sample).where(Sample.order_id == order.id, Sample.status != "rejected")
    ).all()
    sample_codes, _sample_status, collected_at, received_at = _sample_summary(samples)
    param_rows = _build_parameter_rows(db, order)

    return {
        "report_code": order.report_code or order.order_code,
        "generated_at": datetime.now().isoformat(),
        "approved_at": order.approved_at.isoformat() if order.approved_at else None,
        "approved_by_name": (
            lab.default_signatory_name.strip()
            if lab and lab.default_signatory_name and lab.default_signatory_name.strip()
            else None
        ),
        "approved_by_qualification": (
            lab.default_signatory_qualification.strip()
            if lab and lab.default_signatory_qualification and lab.default_signatory_qualification.strip()
            else None
        ),
        "approved_by_designation": (
            lab.default_signatory_designation.strip()
            if lab and lab.default_signatory_designation and lab.default_signatory_designation.strip()
            else None
        ),
        "lab": {
            "lab_name": lab.lab_name if lab else "",
            "tagline": lab.tagline if lab else None,
            "address": lab.address if lab else None,
            "city": lab.city if lab else None,
            "state": lab.state if lab else None,
            "pin_code": lab.pin_code if lab else None,
            "phone": lab.phone if lab else None,
            "email": lab.email if lab else None,
            "website": lab.website if lab else None,
            "registration_number": lab.registration_number if lab else None,
            "accreditation_info": lab.accreditation_info if lab else None,
            "logo_data_url": lab.logo_data_url if lab else None,
            "report_header_note": lab.report_header_note if lab else None,
            "report_footer_note": lab.report_footer_note if lab else None,
            "report_disclaimer": lab.report_disclaimer if lab else None,
            "default_signatory_name": lab.default_signatory_name if lab else None,
            "default_signatory_qualification": lab.default_signatory_qualification if lab else None,
            "default_signatory_designation": lab.default_signatory_designation if lab else None,
            "default_signatory_reg_no": lab.default_signatory_reg_no if lab else None,
            "default_signatory_signature_data_url": (
                lab.default_signatory_signature_data_url if lab else None
            ),
            "show_patient_phone_on_report": lab.show_patient_phone_on_report if lab else True,
            "report_accent_color": (lab.report_accent_color if lab and lab.report_accent_color else "#0f766e"),
            "report_header_style": (lab.report_header_style if lab and lab.report_header_style else "classic"),
            "letterhead_top_margin_mm": (lab.letterhead_top_margin_mm if lab and lab.letterhead_top_margin_mm else 14.0),
            "show_qr_code_on_report": (lab.show_qr_code_on_report if lab else True),
            "show_specimen_on_report": (lab.show_specimen_on_report if lab else True),
            "public_base_url": (lab.public_base_url if lab else None),
        },
        "patient": {
            "code": order.patient.patient_code,
            "name": order.patient.full_name,
            "gender": order.patient.gender,
            "age": _patient_age_years(order.patient),
            "phone": order.patient.phone,
        },
        "order": {
            "order_code": order.order_code,
            "referring_doctor": _doctor_name(order),
            "sample_codes": sample_codes,
            "collection_date": collected_at.isoformat() if collected_at else None,
            "received_date": received_at.isoformat() if received_at else None,
        },
        "parameters": [r.model_dump() for r in param_rows],
    }


@router.get("/queue", response_model=ResultQueueResponse)
def list_result_queue(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Order)
        .options(
            joinedload(Order.patient),
            joinedload(Order.doctor),
            joinedload(Order.visit).joinedload(PatientVisit.doctor),
            selectinload(Order.items),
        )
        .where(Order.lab_id == current_user.lab_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )

    if status_filter and status_filter != "all":
        if status_filter == "completed":
            stmt = stmt.where(Order.status.in_(("approved", "report_generated")))
        else:
            stmt = stmt.where(Order.status == status_filter)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.join(Order.patient).where(
            or_(
                Order.order_code.ilike(pattern),
                Order.report_code.ilike(pattern),
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
                Patient.phone.ilike(pattern),
            )
        )

    orders = db.scalars(stmt).all()
    if not orders:
        return ResultQueueResponse(items=[], total=0)

    order_ids = [o.id for o in orders]
    all_samples = db.scalars(
        select(Sample).where(Sample.order_id.in_(order_ids))
    ).all()
    samples_by_order: dict[int, list[Sample]] = {}
    for s in all_samples:
        samples_by_order.setdefault(s.order_id, []).append(s)

    all_entries = db.scalars(
        select(ResultEntry).where(ResultEntry.order_id.in_(order_ids))
    ).all()
    entries_by_order: dict[int, list[ResultEntry]] = {}
    for e in all_entries:
        entries_by_order.setdefault(e.order_id, []).append(e)

    gen_order_ids = set(
        db.scalars(
            select(GeneratedReport.order_id).where(GeneratedReport.order_id.in_(order_ids))
        ).all()
    )

    # Parameter counts per test
    test_ids = {i.test_id for o in orders for i in o.items}
    param_counts: dict[int, int] = {}
    if test_ids:
        for t in db.scalars(
            select(Test).options(selectinload(Test.parameters)).where(Test.id.in_(test_ids))
        ).all():
            enabled = sum(1 for p in t.parameters if p.is_enabled)
            param_counts[t.id] = enabled if enabled > 0 else 1

    queue_items: list[ResultQueueItem] = []
    for o in orders:
        sample_codes, sample_status, _, _ = _sample_summary(samples_by_order.get(o.id, []))
        total_params = sum(param_counts.get(i.test_id, 1) for i in o.items)
        entries = entries_by_order.get(o.id, [])
        entered = sum(
            1
            for e in entries
            if e.value_numeric is not None or (e.value_text and e.value_text.strip())
        )
        abnormal = sum(
            1
            for e in entries
            if (e.flag or "").lower() in ("low", "high", "critical_low", "critical_high", "abnormal")
        )
        queue_items.append(
            ResultQueueItem(
                order_id=o.id,
                order_code=o.order_code,
                report_code=o.report_code,
                patient_id=o.patient_id,
                patient_code=o.patient.patient_code,
                patient_name=o.patient.full_name,
                patient_gender=o.patient.gender,
                patient_age=_patient_age_years(o.patient),
                referring_doctor=_doctor_name(o),
                order_status=o.status,
                test_names=[i.test_name_snapshot for i in o.items],
                sample_codes=sample_codes,
                sample_status=sample_status,
                total_parameters=total_params,
                entered_parameters=entered,
                abnormal_count=abnormal,
                has_generated_report=o.id in gen_order_ids,
                created_at=o.created_at,
                result_entered_at=o.result_entered_at,
                approved_at=o.approved_at,
            )
        )

    return ResultQueueResponse(items=queue_items, total=len(queue_items))


@router.get("/orders/{order_id}", response_model=ResultOrderSheet)
def get_order_result_sheet(
    order_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = _load_order_full(db, order_id, current_user.lab_id)
    samples = db.scalars(select(Sample).where(Sample.order_id == order.id)).all()
    sample_codes, sample_status, collected_at, received_at = _sample_summary(samples)
    parameters = _build_parameter_rows(db, order)

    audits = db.scalars(
        select(ResultAuditEntry)
        .where(ResultAuditEntry.order_id == order.id)
        .order_by(ResultAuditEntry.created_at.desc(), ResultAuditEntry.id.desc())
    ).all()

    reports = db.scalars(
        select(GeneratedReport)
        .where(GeneratedReport.order_id == order.id)
        .order_by(GeneratedReport.version.desc())
    ).all()

    approver_name = None
    if order.approved_by_id:
        approver = db.get(StaffUser, order.approved_by_id)
        if approver:
            approver_name = approver.full_name

    lab = db.get(LabSetting, order.lab_id)
    return ResultOrderSheet(
        order_id=order.id,
        order_code=order.order_code,
        report_code=order.report_code,
        order_status=order.status,
        patient_id=order.patient_id,
        patient_code=order.patient.patient_code,
        patient_name=order.patient.full_name,
        patient_gender=order.patient.gender,
        patient_age=_patient_age_years(order.patient),
        patient_phone=order.patient.phone,
        referring_doctor=_doctor_name(order),
        visit_code=order.visit.visit_code if order.visit else None,
        sample_codes=sample_codes,
        sample_status=sample_status,
        collection_date=collected_at,
        received_date=received_at,
        result_entered_at=order.result_entered_at,
        reviewed_at=order.reviewed_at,
        approved_at=order.approved_at,
        approved_by_name=approver_name,
        created_at=order.created_at,
        parameters=parameters,
        audit_history=[ResultAuditItem.model_validate(a) for a in audits],
        generated_reports=[
            GeneratedReportMeta(
                id=r.id,
                order_id=r.order_id,
                report_code=r.report_code,
                version=r.version,
                share_token=r.share_token,
                qr_url=build_qr_url(r.share_token, lab.public_base_url if lab else None),
                pdf_filename=r.pdf_filename,
                approved_by_name=r.approved_by_name,
                approved_by_designation=r.approved_by_designation,
                approved_at=r.approved_at,
                generated_by_name=r.generated_by_name,
                generated_at=r.generated_at,
            )
            for r in reports
        ],
    )


@router.put("/orders/{order_id}", response_model=ResultOrderSheet)
def save_order_results(
    order_id: int,
    payload: SaveResultsRequest,
    current_user: StaffUser = Depends(
        require_roles("administrator", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    order = _load_order_full(db, order_id, current_user.lab_id)
    if order.status in ("approved", "report_generated") and current_user.role != "administrator":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Approved/generated reports are locked. Only an Administrator can create an amended revision.",
        )

    patient_age = _patient_age_years(order.patient)
    item_by_test = {item.test_id: item for item in order.items}
    test_ids = list({v.test_id for v in payload.values} | set(item_by_test.keys()))
    tests = db.scalars(
        select(Test)
        .options(selectinload(Test.parameters).selectinload(TestParameter.reference_intervals))
        .where(Test.id.in_(test_ids))
    ).all()
    test_map = {t.id: t for t in tests}

    existing_entries = db.scalars(
        select(ResultEntry).where(ResultEntry.order_id == order.id)
    ).all()
    entry_map: dict[tuple[int, str], ResultEntry] = {
        (e.test_id, e.parameter_code_snapshot): e for e in existing_entries
    }

    now = datetime.now()
    changed_count = 0

    for item_in in payload.values:
        test = test_map.get(item_in.test_id)
        if test is None:
            continue
        order_item = item_by_test.get(test.id)
        param = next(
            (p for p in test.parameters if p.parameter_code == item_in.parameter_code),
            None,
        )
        interval = (
            _pick_reference_interval(
                param.reference_intervals, order.patient.gender, patient_age
            )
            if param
            else None
        )
        result_type = param.result_type if param else "qualitative"
        val_num = item_in.value_numeric
        val_txt = item_in.value_text.strip() if item_in.value_text else None

        if result_type == "numerical" and val_txt and val_num is None:
            try:
                val_num = float(val_txt)
                val_txt = None
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Parameter '{param.parameter_name if param else item_in.parameter_code}' requires a numerical value.",
                )

        new_flag = _compute_flag(
            result_type=result_type,
            value_numeric=val_num,
            value_text=val_txt,
            interval=interval,
        )
        new_display = f"{val_num:g}" if val_num is not None else (val_txt or "")

        key = (test.id, item_in.parameter_code)
        entry = entry_map.get(key)
        if entry is None:
            if val_num is None and not val_txt and not item_in.remarks:
                continue
            entry = ResultEntry(
                lab_id=order.lab_id,
                order_id=order.id,
                order_item_id=item_in.order_item_id or (order_item.id if order_item else None),
                test_id=test.id,
                parameter_id=param.id if param else None,
                test_code_snapshot=order_item.test_code_snapshot if order_item else test.code,
                test_name_snapshot=order_item.test_name_snapshot if order_item else test.name,
                department_snapshot=(
                    order_item.department_snapshot if order_item else (test.department or "OTHER")
                ),
                parameter_code_snapshot=item_in.parameter_code,
                parameter_name_snapshot=param.parameter_name if param else test.name,
                group_name_snapshot=param.group_name if param else None,
                result_type_snapshot=result_type,
                unit_snapshot=param.unit if param else None,
                reference_text_snapshot=_format_interval_text(interval),
                lower_limit_snapshot=interval.lower_limit if interval else None,
                upper_limit_snapshot=interval.upper_limit if interval else None,
                display_order=param.display_order if param else 1,
                value_numeric=val_num,
                value_text=val_txt,
                flag=new_flag,
                remarks=item_in.remarks,
                entered_by_id=current_user.id,
                entered_at=now,
                updated_at=now,
            )
            db.add(entry)
            db.flush()
            entry_map[key] = entry
            db.add(
                ResultAuditEntry(
                    lab_id=order.lab_id,
                    order_id=order.id,
                    result_entry_id=entry.id,
                    parameter_name=entry.parameter_name_snapshot,
                    old_value=None,
                    new_value=new_display or None,
                    old_flag=None,
                    new_flag=new_flag,
                    reason=payload.reason or "Initial result entry",
                    staff_user_id=current_user.id,
                    staff_name=current_user.full_name,
                    staff_role=current_user.role,
                    created_at=now,
                )
            )
            changed_count += 1
        else:
            old_display = (
                f"{entry.value_numeric:g}"
                if entry.value_numeric is not None
                else (entry.value_text or "")
            )
            old_flag = entry.flag
            if old_display != new_display or (entry.remarks or "") != (item_in.remarks or ""):
                entry.value_numeric = val_num
                entry.value_text = val_txt
                entry.flag = new_flag
                entry.remarks = item_in.remarks
                entry.reference_text_snapshot = _format_interval_text(interval) or entry.reference_text_snapshot
                entry.lower_limit_snapshot = interval.lower_limit if interval else entry.lower_limit_snapshot
                entry.upper_limit_snapshot = interval.upper_limit if interval else entry.upper_limit_snapshot
                entry.updated_at = now
                db.add(
                    ResultAuditEntry(
                        lab_id=order.lab_id,
                        order_id=order.id,
                        result_entry_id=entry.id,
                        parameter_name=entry.parameter_name_snapshot,
                        old_value=old_display or None,
                        new_value=new_display or None,
                        old_flag=old_flag,
                        new_flag=new_flag,
                        reason=payload.reason or "Result updated",
                        staff_user_id=current_user.id,
                        staff_name=current_user.full_name,
                        staff_role=current_user.role,
                        created_at=now,
                    )
                )
                changed_count += 1

    db.flush()

    if payload.action == "submit_for_approval":
        # Prevent accidental submission of incomplete results
        rows = _build_parameter_rows(db, order)
        missing = [
            r.parameter_name
            for r in rows
            if r.value_numeric is None and (r.value_text is None or not r.value_text.strip())
        ]
        if missing:
            sample_list = ", ".join(missing[:5])
            suffix = f" (+{len(missing) - 5} more)" if len(missing) > 5 else ""
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Cannot submit incomplete results. Missing value(s) for: {sample_list}{suffix}. Save as Draft instead.",
            )
        order.result_entered_at = order.result_entered_at or now
        order.reviewed_at = now
        order.status = "reviewed"
        record_audit_log(
            db,
            user=current_user,
            action="results.submit_for_approval",
            entity_type="order",
            entity_id=order.report_code or order.order_code,
            summary=f"Submitted complete results for {order.order_code} to Awaiting Approval.",
        )
    else:
        if order.status == "booked":
            order.status = "draft"
        order.result_entered_at = order.result_entered_at or now
        record_audit_log(
            db,
            user=current_user,
            action="results.save_draft",
            entity_type="order",
            entity_id=order.report_code or order.order_code,
            summary=f"Saved draft results for {order.order_code} ({changed_count} change(s)).",
        )

    db.commit()
    return get_order_result_sheet(order.id, current_user=current_user, db=db)


@router.post("/orders/{order_id}/approve", response_model=ResultOrderSheet)
def approve_and_generate_report(
    order_id: int,
    payload: ApproveReportRequest = ApproveReportRequest(),
    current_user: StaffUser = Depends(require_roles("administrator", "approver")),
    db: Session = Depends(get_db),
):
    order = _load_order_full(db, order_id, current_user.lab_id)
    if order.status == "booked":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve an order before results are entered.",
        )

    rows = _build_parameter_rows(db, order)
    if rows:
        missing = [
            r.parameter_name
            for r in rows
            if r.value_numeric is None and (r.value_text is None or not r.value_text.strip())
        ]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Cannot approve incomplete report. Missing value(s) for: {', '.join(missing[:5])}.",
            )

    now = datetime.now()
    order.result_entered_at = order.result_entered_at or now
    order.reviewed_at = order.reviewed_at or now
    order.approved_at = now
    order.approved_by_id = current_user.id
    order.status = "report_generated"

    existing_versions = db.scalars(
        select(GeneratedReport.version).where(GeneratedReport.order_id == order.id)
    ).all()
    next_version = (max(existing_versions) if existing_versions else 0) + 1
    report_code = order.report_code or order.order_code

    snapshot = _build_report_snapshot(db, order, current_user)
    share_token = generate_share_token()
    lab = db.get(LabSetting, order.lab_id)
    snapshot["share_token"] = share_token
    snapshot["qr_url"] = build_qr_url(share_token, lab.public_base_url if lab else None)

    filename = f"{report_code}_v{next_version}.pdf"
    gen = GeneratedReport(
        lab_id=order.lab_id,
        order_id=order.id,
        report_code=report_code,
        version=next_version,
        share_token=share_token,
        snapshot_json=json.dumps(snapshot, default=str),
        pdf_filename=filename,
        approved_by_name=snapshot.get("approved_by_name") or "",
        approved_by_designation=snapshot.get("approved_by_designation"),
        approved_at=now,
        generated_by_id=current_user.id,
        generated_by_name=current_user.full_name,
        generated_at=now,
    )
    db.add(gen)

    record_audit_log(
        db,
        user=current_user,
        action="report.approve_and_generate",
        entity_type="report",
        entity_id=report_code,
        summary=(
            f"Approved & generated PDF report {report_code} v{next_version}"
            + (f" ({payload.notes})" if payload.notes else ".")
        ),
    )
    db.commit()
    return get_order_result_sheet(order.id, current_user=current_user, db=db)


@router.get("/orders/{order_id}/pdf")
def download_order_pdf(
    order_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = _load_order_full(db, order_id, current_user.lab_id)
    latest_report = db.scalar(
        select(GeneratedReport)
        .where(GeneratedReport.order_id == order.id)
        .order_by(GeneratedReport.version.desc())
        .limit(1)
    )

    if latest_report is not None:
        snapshot = json.loads(latest_report.snapshot_json)
        if not latest_report.share_token:
            latest_report.share_token = generate_share_token()
            db.commit()
        if not snapshot.get("qr_url"):
            lab = db.get(LabSetting, order.lab_id)
            snapshot["share_token"] = latest_report.share_token
            snapshot["qr_url"] = build_qr_url(
                latest_report.share_token, lab.public_base_url if lab else None
            )
        pdf_bytes = build_lab_report_pdf(snapshot, is_draft=False)
        filename = latest_report.pdf_filename
    else:
        approver = db.get(StaffUser, order.approved_by_id) if order.approved_by_id else None
        snapshot = _build_report_snapshot(db, order, approver)
        is_draft = order.status not in ("approved", "report_generated")
        pdf_bytes = build_lab_report_pdf(snapshot, is_draft=is_draft)
        code = order.report_code or order.order_code
        filename = f"{code}_{'draft' if is_draft else 'final'}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/{report_id}/pdf")
def download_generated_report_version(
    report_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = db.get(GeneratedReport, report_id)
    if report is None or report.lab_id != current_user.lab_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Generated report not found."
        )
    snapshot = json.loads(report.snapshot_json)
    if not report.share_token:
        report.share_token = generate_share_token()
        db.commit()
    if not snapshot.get("qr_url"):
        lab = db.get(LabSetting, report.lab_id)
        snapshot["share_token"] = report.share_token
        snapshot["qr_url"] = build_qr_url(report.share_token, lab.public_base_url if lab else None)
    pdf_bytes = build_lab_report_pdf(snapshot, is_draft=False)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report.pdf_filename}"'},
    )


# ---------------------------------------------------------------------------
# Phase 4: Direct Image-to-Result Upload & AI Double-Check Verification
# ---------------------------------------------------------------------------


class ManualConfirmRequest(BaseModel):
    notes: str | None = None


class SourceImageUploadRequest(BaseModel):
    filename: str = "source_image.jpg"
    content_type: str | None = None
    image_data_url: str


def _serialize_upload(u: ReportSourceUpload) -> dict:
    return {
        "id": u.id,
        "order_id": u.order_id,
        "filename": u.filename,
        "content_type": u.content_type,
        "file_size_bytes": u.file_size_bytes,
        "image_data_url": u.image_data_url,
        "extraction_status": u.extraction_status,
        "verification_mode": u.verification_mode,
        "extracted": json.loads(u.extracted_json) if u.extracted_json else [],
        "verification": json.loads(u.verification_json) if u.verification_json else None,
        "notes": u.notes,
        "uploaded_by_name": u.uploaded_by_name,
        "verified_by_name": u.verified_by_name,
        "verified_at": u.verified_at.isoformat() if u.verified_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.get("/orders/{order_id}/uploads")
def list_order_source_uploads(
    order_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _load_order_full(db, order_id, current_user.lab_id)
    rows = db.scalars(
        select(ReportSourceUpload)
        .where(
            ReportSourceUpload.order_id == order_id,
            ReportSourceUpload.lab_id == current_user.lab_id,
        )
        .order_by(ReportSourceUpload.created_at.desc())
    ).all()
    return [_serialize_upload(r) for r in rows]


def _make_qr_svg_data_url(url: str, size: int = 200) -> str:
    """Render a crisp vector QR code as a base64 SVG data URL (zero extra dependencies)."""
    qr = QrCodeWidget(url)
    bounds = qr.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    drawing = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    drawing.add(qr)
    svg_str = renderSVG.drawToString(drawing)
    svg_bytes = svg_str.encode("utf-8") if isinstance(svg_str, str) else svg_str
    return f"data:image/svg+xml;base64,{base64.b64encode(svg_bytes).decode('ascii')}"


def _auto_seed_extracted_values(
    db: Session,
    order: Order,
    extracted_items: list[dict[str, Any]],
    *,
    actor_id: Optional[int],
    actor_name: str,
    actor_role: str,
    filename: str,
) -> list[str]:
    """Automatically save extracted image values into result_entries with flagging & audit trail."""
    if not extracted_items:
        return []
    # Do not overwrite already approved/generated reports automatically
    if order.status in ("approved", "report_generated"):
        return []

    patient_age = _patient_age_years(order.patient)
    item_by_test = {item.test_id: item for item in order.items}
    test_ids = list(item_by_test.keys())
    if not test_ids:
        return []

    tests = db.scalars(
        select(Test)
        .options(selectinload(Test.parameters).selectinload(TestParameter.reference_intervals))
        .where(Test.id.in_(test_ids))
    ).all()
    param_by_id: dict[int, tuple[Test, TestParameter]] = {}
    param_by_code: dict[str, tuple[Test, TestParameter]] = {}
    for t in tests:
        for p in t.parameters:
            param_by_id[p.id] = (t, p)
            param_by_code[p.parameter_code.upper()] = (t, p)

    existing_entries = db.scalars(
        select(ResultEntry).where(ResultEntry.order_id == order.id)
    ).all()
    entry_map: dict[tuple[int, str], ResultEntry] = {
        (e.test_id, e.parameter_code_snapshot): e for e in existing_entries
    }

    now = datetime.now()
    seeded_names: list[str] = []

    for ext in extracted_items:
        match = None
        pid = ext.get("parameter_id")
        if pid is not None:
            try:
                match = param_by_id.get(int(pid))
            except (TypeError, ValueError):
                match = None
        if match is None and ext.get("parameter_code"):
            match = param_by_code.get(str(ext["parameter_code"]).strip().upper())
        if match is None:
            continue

        test, param = match
        order_item = item_by_test.get(test.id)
        val_num = ext.get("value_numeric")
        val_txt = str(ext["value_text"]).strip() if ext.get("value_text") else None
        if val_num is not None:
            try:
                val_num = float(val_num)
            except (TypeError, ValueError):
                val_txt = val_txt or str(val_num)
                val_num = None
        if param.result_type == "numerical" and val_txt and val_num is None:
            try:
                val_num = float(val_txt)
                val_txt = None
            except ValueError:
                pass
        if val_num is None and not val_txt:
            continue

        interval = _pick_reference_interval(
            param.reference_intervals, order.patient.gender, patient_age
        )
        new_flag = _compute_flag(
            result_type=param.result_type,
            value_numeric=val_num,
            value_text=val_txt,
            interval=interval,
        )
        new_display = f"{val_num:g}" if val_num is not None else (val_txt or "")
        key = (test.id, param.parameter_code)
        entry = entry_map.get(key)

        if entry is None:
            entry = ResultEntry(
                lab_id=order.lab_id,
                order_id=order.id,
                order_item_id=order_item.id if order_item else None,
                test_id=test.id,
                parameter_id=param.id,
                test_code_snapshot=order_item.test_code_snapshot if order_item else test.code,
                test_name_snapshot=order_item.test_name_snapshot if order_item else test.name,
                department_snapshot=(
                    order_item.department_snapshot if order_item else (test.department or "OTHER")
                ),
                parameter_code_snapshot=param.parameter_code,
                parameter_name_snapshot=param.parameter_name,
                group_name_snapshot=param.group_name,
                result_type_snapshot=param.result_type,
                unit_snapshot=param.unit,
                reference_text_snapshot=_format_interval_text(interval),
                lower_limit_snapshot=interval.lower_limit if interval else None,
                upper_limit_snapshot=interval.upper_limit if interval else None,
                display_order=param.display_order,
                value_numeric=val_num,
                value_text=val_txt,
                flag=new_flag,
                remarks=f"Auto-seeded from image: {filename}",
                entered_by_id=actor_id,
                entered_at=now,
                updated_at=now,
            )
            db.add(entry)
            db.flush()
            entry_map[key] = entry
            old_val = None
            old_flag = None
        else:
            old_val = (
                f"{entry.value_numeric:g}"
                if entry.value_numeric is not None
                else entry.value_text
            )
            old_flag = entry.flag
            entry.value_numeric = val_num
            entry.value_text = val_txt
            entry.flag = new_flag
            entry.reference_text_snapshot = (
                _format_interval_text(interval) or entry.reference_text_snapshot
            )
            entry.lower_limit_snapshot = (
                interval.lower_limit if interval else entry.lower_limit_snapshot
            )
            entry.upper_limit_snapshot = (
                interval.upper_limit if interval else entry.upper_limit_snapshot
            )
            entry.updated_at = now

        db.add(
            ResultAuditEntry(
                lab_id=order.lab_id,
                order_id=order.id,
                result_entry_id=entry.id,
                parameter_name=entry.parameter_name_snapshot,
                old_value=old_val,
                new_value=new_display or None,
                old_flag=old_flag,
                new_flag=new_flag,
                reason=f"Auto-seeded from uploaded image '{filename}'",
                staff_user_id=actor_id,
                staff_name=actor_name,
                staff_role=actor_role,
                created_at=now,
            )
        )
        seeded_names.append(param.parameter_name)

    if seeded_names:
        order.result_entered_at = order.result_entered_at or now
        if order.status == "booked":
            order.status = "draft"
    return seeded_names


def process_source_image_upload(
    db: Session,
    order: Order,
    *,
    filename: str,
    content_type: str | None,
    image_data_url: str,
    actor_id: Optional[int],
    actor_name: str,
    actor_role: str,
    source_label: str = "laptop",
) -> tuple[ReportSourceUpload, list[str]]:
    """Shared pipeline: validate image -> extract -> auto-seed DB results -> AI double-check."""
    if "," not in image_data_url or not image_data_url.startswith("data:"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be a valid base64 data URL (PNG, JPEG, or WebP).",
        )
    header, b64_part = image_data_url.split(",", 1)
    inferred_mime = header.split(";")[0].replace("data:", "").strip() or content_type
    try:
        raw = base64.b64decode(b64_part, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 image payload.",
        ) from exc

    try:
        mime, data_url, size_bytes = validate_and_encode_image(raw, inferred_mime)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    # Build expected parameter list straight from DB order items
    item_test_ids = [item.test_id for item in order.items]
    tests = db.scalars(
        select(Test)
        .options(selectinload(Test.parameters))
        .where(Test.id.in_(item_test_ids))
    ).all() if item_test_ids else []
    expected_params: list[dict[str, Any]] = []
    for t in tests:
        for p in t.parameters:
            if not p.is_enabled:
                continue
            expected_params.append(
                {
                    "parameter_id": p.id,
                    "parameter_code": p.parameter_code,
                    "parameter_name": p.parameter_name,
                    "unit": p.unit,
                    "result_type": p.result_type,
                }
            )

    safe_name = (filename or "source_image.jpg")[:180]
    extraction = extract_results_from_image(data_url, expected_params)
    extracted_items = extraction.get("extracted", [])

    # Step 2: Automatically seed extracted values straight into result_entries (no manual typing!)
    seeded_names = _auto_seed_extracted_values(
        db,
        order,
        extracted_items,
        actor_id=actor_id,
        actor_name=actor_name,
        actor_role=actor_role,
        filename=safe_name,
    )

    # Step 3: Immediately double-check seeded DB results against the uploaded source image!
    verification = None
    final_status = extraction["extraction_status"]
    final_mode = extraction["verification_mode"]
    summary_note = extraction.get("message", "")

    if seeded_names:
        db.flush()
        entries = db.scalars(
            select(ResultEntry).where(ResultEntry.order_id == order.id)
        ).all()
        seeded_params_payload = [
            {
                "parameter_id": e.parameter_id,
                "parameter_code": e.parameter_code_snapshot,
                "parameter_name": e.parameter_name_snapshot,
                "value_numeric": e.value_numeric,
                "value_text": e.value_text,
                "unit": e.unit_snapshot,
            }
            for e in entries
        ]
        verification = verify_results_against_image(data_url, seeded_params_payload)
        final_status = verification["status"]
        final_mode = verification["verification_mode"]
        summary_note = (
            f"Auto-seeded {len(seeded_names)} parameter(s) from {source_label} photo. "
            + verification.get("summary", "")
        )

    upload = ReportSourceUpload(
        lab_id=order.lab_id,
        order_id=order.id,
        filename=safe_name,
        content_type=mime,
        file_size_bytes=size_bytes,
        image_data_url=data_url,
        extraction_status=final_status,
        verification_mode=final_mode,
        extracted_json=json.dumps(extracted_items),
        verification_json=json.dumps(verification) if verification else None,
        notes=summary_note[:500],
        uploaded_by_id=actor_id,
        uploaded_by_name=actor_name,
        verified_at=datetime.now() if verification and final_status == "verified" else None,
        verified_by_id=actor_id if verification and final_status == "verified" else None,
        verified_by_name=(
            f"AI Vision ({final_mode})"
            if verification and final_status == "verified"
            else None
        ),
    )
    db.add(upload)
    db.flush()
    return upload, seeded_names


@router.post("/orders/{order_id}/uploads", status_code=status.HTTP_201_CREATED)
def upload_order_source_image(
    order_id: int,
    payload: SourceImageUploadRequest,
    current_user: StaffUser = Depends(
        require_roles("administrator", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    """Upload a lab analyzer/worksheet photo, auto-seed extracted results, and run AI double-check."""
    order = _load_order_full(db, order_id, current_user.lab_id)
    upload, seeded_names = process_source_image_upload(
        db,
        order,
        filename=payload.filename,
        content_type=payload.content_type,
        image_data_url=payload.image_data_url,
        actor_id=current_user.id,
        actor_name=current_user.full_name,
        actor_role=current_user.role,
        source_label="laptop",
    )
    record_audit_log(
        db,
        user=current_user,
        action="result_image.upload",
        entity_type="order",
        entity_id=order.order_code,
        summary=(
            f"Uploaded result image '{upload.filename}' "
            f"(auto-seeded: {len(seeded_names)}, status: {upload.extraction_status})."
        ),
    )
    db.commit()
    db.refresh(upload)
    data = _serialize_upload(upload)
    data["auto_seeded_count"] = len(seeded_names)
    data["auto_seeded_parameters"] = seeded_names
    return data


@router.post("/orders/{order_id}/phone-upload-session", status_code=status.HTTP_201_CREATED)
def create_phone_upload_session(
    order_id: int,
    current_user: StaffUser = Depends(
        require_roles("administrator", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    """Create a temporary 30-minute QR code / link so a technician can upload from their phone."""
    order = _load_order_full(db, order_id, current_user.lab_id)
    lab = db.get(LabSetting, current_user.lab_id)
    base = (
        lab.public_base_url if lab and lab.public_base_url else "http://127.0.0.1:5173"
    ).strip().rstrip("/")
    token = generate_share_token()
    expires_at = datetime.now() + timedelta(minutes=30)

    session = PhoneUploadSession(
        lab_id=order.lab_id,
        order_id=order.id,
        token=token,
        status="pending",
        created_by_id=current_user.id,
        created_by_name=current_user.full_name,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    upload_url = f"{base}/u/{token}"
    return {
        "token": token,
        "order_id": order.id,
        "order_code": order.order_code,
        "upload_url": upload_url,
        "qr_svg_data_url": _make_qr_svg_data_url(upload_url, size=200),
        "status": session.status,
        "expires_at": session.expires_at.isoformat(),
    }


@router.get("/orders/{order_id}/phone-upload-session/{token}")
def get_phone_upload_session_status(
    order_id: int,
    token: str,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Poll whether a technician has finished uploading a photo from their phone."""
    session = db.scalar(
        select(PhoneUploadSession).where(
            PhoneUploadSession.order_id == order_id,
            PhoneUploadSession.token == token,
            PhoneUploadSession.lab_id == current_user.lab_id,
        )
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Phone upload session not found."
        )
    if session.status == "pending" and session.expires_at < datetime.now():
        session.status = "expired"
        db.commit()
    return {
        "token": session.token,
        "status": session.status,
        "upload_id": session.upload_id,
        "expires_at": session.expires_at.isoformat(),
    }


@router.post("/orders/{order_id}/uploads/{upload_id}/verify")
def verify_upload_against_results(
    order_id: int,
    upload_id: int,
    current_user: StaffUser = Depends(
        require_roles("administrator", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    """Double-check currently entered parameter results against the uploaded source image."""
    order = _load_order_full(db, order_id, current_user.lab_id)
    upload = db.get(ReportSourceUpload, upload_id)
    if (
        upload is None
        or upload.order_id != order.id
        or upload.lab_id != current_user.lab_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded source image not found."
        )

    sheet = get_order_result_sheet(order.id, current_user=current_user, db=db)
    current_params = [p.model_dump() for p in sheet.parameters]
    result = verify_results_against_image(upload.image_data_url, current_params)

    upload.verification_mode = result["verification_mode"]
    upload.verification_json = json.dumps(result)
    upload.extraction_status = result["status"]
    upload.notes = result.get("summary", "")[:500]
    if result["status"] == "verified":
        upload.verified_at = datetime.now()
        upload.verified_by_id = current_user.id
        upload.verified_by_name = (
            f"AI Vision ({result['verification_mode']}) · triggered by {current_user.full_name}"
        )

    record_audit_log(
        db,
        user=current_user,
        action="result_image.verify",
        entity_type="order",
        entity_id=order.order_code,
        summary=f"Image verification run on '{upload.filename}': {result['status']} ({result['verification_mode']}).",
    )
    db.commit()
    db.refresh(upload)
    return _serialize_upload(upload)


@router.post("/orders/{order_id}/uploads/{upload_id}/confirm-manual")
def confirm_manual_image_check(
    order_id: int,
    upload_id: int,
    payload: ManualConfirmRequest,
    current_user: StaffUser = Depends(
        require_roles("administrator", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    """Record explicit human double-check confirmation of entered values against source image."""
    order = _load_order_full(db, order_id, current_user.lab_id)
    upload = db.get(ReportSourceUpload, upload_id)
    if (
        upload is None
        or upload.order_id != order.id
        or upload.lab_id != current_user.lab_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded source image not found."
        )

    upload.extraction_status = "verified"
    upload.verified_at = datetime.now()
    upload.verified_by_id = current_user.id
    upload.verified_by_name = current_user.full_name
    note_text = (payload.notes or "Manually double-checked against source image.").strip()
    upload.notes = note_text[:500]

    record_audit_log(
        db,
        user=current_user,
        action="result_image.manual_verify",
        entity_type="order",
        entity_id=order.order_code,
        summary=f"Confirmed manual double-check against '{upload.filename}': {note_text}",
    )
    db.commit()
    db.refresh(upload)
    return _serialize_upload(upload)
