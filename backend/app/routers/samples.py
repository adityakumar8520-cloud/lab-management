"""Phase 2: Sample Management & Tracking router.

Provides barcode-ready sample IDs, specimen-grouped generation from orders,
validated chain-of-custody status transitions, rejection reason tracking,
linked recollections, and delayed-sample alerts.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import (
    Order,
    OrderItem,
    Patient,
    Sample,
    SampleEvent,
    SampleOrderItem,
    StaffUser,
    Test,
)
from ..schemas import (
    SampleCreate,
    SampleDetail,
    SampleEventRead,
    SampleGenerateResult,
    SampleLinkedTestItem,
    SampleListResponse,
    SampleOrderCandidate,
    SampleRead,
    SampleRecollectRequest,
    SampleStats,
    SampleStatusTransition,
)
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/samples", tags=["samples"])

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending_collection": {"collected", "rejected"},
    "collected": {"received", "rejected"},
    "received": {"in_processing", "rejected"},
    "in_processing": {"completed", "rejected"},
    "completed": set(),
    "rejected": set(),
}

DELAY_THRESHOLDS_HOURS: dict[str, float] = {
    "stat": 1.0,
    "urgent": 2.0,
    "routine": 4.0,
}


def generate_next_sample_code(db: Session) -> str:
    year = date.today().year
    codes = db.scalars(select(Sample.sample_code)).all()
    max_seq = 0
    for code in codes:
        if code and "-" in code:
            tail = code.rsplit("-", 1)[-1]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"LP-S-{year}-{max_seq + 1:06d}"


def infer_container_type(specimen_type: str) -> str:
    lower = specimen_type.lower()
    if "edta" in lower or "whole blood" in lower or "cbc" in lower:
        return "EDTA Tube (Purple)"
    if "citrate" in lower or "coag" in lower or "pt" in lower:
        return "Sodium Citrate (Blue)"
    if "fluoride" in lower or "glucose" in lower or "fbs" in lower or "ppbs" in lower:
        return "Sodium Fluoride (Grey)"
    if "serum" in lower:
        return "SST / Gel Tube (Yellow)"
    if "urine" in lower:
        return "Sterile Urine Container"
    if "stool" in lower or "feces" in lower:
        return "Sterile Stool Container"
    if "swab" in lower or "sputum" in lower or "culture" in lower:
        return "Swab / Transport Media"
    if "blood" in lower:
        return "Plain Tube (Red)"
    return "Other"


def _is_sample_delayed(sample: Sample, now: Optional[datetime] = None) -> bool:
    if sample.status in ("completed", "rejected"):
        return False
    ref_time = now or datetime.now()
    anchor = sample.collected_at or sample.created_at
    if not anchor:
        return False
    threshold_hours = DELAY_THRESHOLDS_HOURS.get(sample.priority, 4.0)
    return (ref_time - anchor) > timedelta(hours=threshold_hours)


def _record_event(
    db: Session,
    *,
    sample: Sample,
    from_status: Optional[str],
    to_status: str,
    user: StaffUser,
    notes: Optional[str] = None,
) -> None:
    db.add(
        SampleEvent(
            lab_id=sample.lab_id,
            sample_id=sample.id,
            from_status=from_status,
            to_status=to_status,
            staff_user_id=user.id,
            staff_name=user.full_name,
            staff_role=user.role,
            notes=notes,
            created_at=datetime.now(),
        )
    )


def _to_sample_read(sample: Sample, now: Optional[datetime] = None) -> SampleRead:
    linked_tests = [
        SampleLinkedTestItem(
            order_item_id=link.order_item_id,
            test_code=link.order_item.test_code_snapshot,
            test_name=link.order_item.test_name_snapshot,
            department=link.order_item.department_snapshot,
        )
        for link in sample.item_links
        if link.order_item is not None
    ]
    return SampleRead(
        id=sample.id,
        sample_code=sample.sample_code,
        order_id=sample.order_id,
        order_code=sample.order.order_code,
        report_code=sample.order.report_code,
        patient_id=sample.patient_id,
        patient_code=sample.patient.patient_code,
        patient_name=sample.patient.full_name,
        patient_phone=sample.patient.phone,
        visit_id=sample.visit_id,
        visit_code=sample.visit.visit_code if sample.visit else None,
        specimen_type=sample.specimen_type,
        container_type=sample.container_type,
        status=sample.status,  # type: ignore[arg-type]
        priority=sample.priority,  # type: ignore[arg-type]
        volume_ml=sample.volume_ml,
        storage_location=sample.storage_location,
        collection_notes=sample.collection_notes,
        rejection_reason=sample.rejection_reason,
        is_recollection=bool(sample.is_recollection),
        parent_sample_id=sample.parent_sample_id,
        is_delayed=_is_sample_delayed(sample, now=now),
        collected_at=sample.collected_at,
        received_at=sample.received_at,
        processing_started_at=sample.processing_started_at,
        completed_at=sample.completed_at,
        rejected_at=sample.rejected_at,
        created_at=sample.created_at,
        updated_at=sample.updated_at,
        linked_tests=linked_tests,
    )


def _load_sample_query():
    return select(Sample).options(
        joinedload(Sample.order),
        joinedload(Sample.patient),
        joinedload(Sample.visit),
        selectinload(Sample.item_links).joinedload(SampleOrderItem.order_item),
    )


def _compute_stats(db: Session, lab_id: int) -> SampleStats:
    all_samples = db.scalars(
        select(Sample).where(Sample.lab_id == lab_id)
    ).all()
    counts: dict[str, int] = defaultdict(int)
    now = datetime.now()
    delayed_count = 0
    for s in all_samples:
        counts[s.status] += 1
        if _is_sample_delayed(s, now=now):
            delayed_count += 1

    order_ids_with_samples = select(Sample.order_id).where(Sample.lab_id == lab_id)
    orders_without_samples = (
        db.scalar(
            select(func.count())
            .select_from(Order)
            .where(
                Order.lab_id == lab_id,
                Order.status != "approved",
                ~Order.id.in_(order_ids_with_samples),
            )
        )
        or 0
    )

    return SampleStats(
        total_samples=len(all_samples),
        pending_collection=counts["pending_collection"],
        collected=counts["collected"],
        received=counts["received"],
        in_processing=counts["in_processing"],
        completed=counts["completed"],
        rejected=counts["rejected"],
        delayed_count=delayed_count,
        orders_without_samples=orders_without_samples,
    )


def _generate_samples_for_order_obj(
    db: Session,
    order: Order,
    current_user: StaffUser,
) -> list[Sample]:
    """Group order items by specimen type and create missing sample tubes."""
    existing_links = db.scalars(
        select(SampleOrderItem.order_item_id)
        .join(Sample, Sample.id == SampleOrderItem.sample_id)
        .where(
            Sample.order_id == order.id,
            Sample.status != "rejected",
        )
    ).all()
    covered_item_ids = set(existing_links)

    existing_any_sample = db.scalar(
        select(func.count()).select_from(Sample).where(Sample.order_id == order.id)
    )

    grouped_items: dict[str, list[OrderItem]] = defaultdict(list)
    for item in order.items:
        if item.id in covered_item_ids:
            continue
        specimen = (
            item.test.specimen_type.strip()
            if item.test and item.test.specimen_type and item.test.specimen_type.strip()
            else "Whole Blood / Serum"
        )
        grouped_items[specimen].append(item)

    created_samples: list[Sample] = []
    if grouped_items:
        now = datetime.now()
        for specimen_type, items in grouped_items.items():
            sample = Sample(
                lab_id=order.lab_id,
                sample_code=generate_next_sample_code(db),
                order_id=order.id,
                patient_id=order.patient_id,
                visit_id=order.visit_id,
                specimen_type=specimen_type,
                container_type=infer_container_type(specimen_type),
                status="pending_collection",
                priority="routine",
                created_at=now,
                updated_at=now,
            )
            db.add(sample)
            db.flush()

            for oi in items:
                db.add(
                    SampleOrderItem(
                        lab_id=order.lab_id,
                        sample_id=sample.id,
                        order_item_id=oi.id,
                    )
                )

            _record_event(
                db,
                sample=sample,
                from_status=None,
                to_status="pending_collection",
                user=current_user,
                notes=f"Generated from order {order.order_code} ({len(items)} test(s)).",
            )
            created_samples.append(sample)
    elif not existing_any_sample:
        # Legacy orders with zero OrderItem rows still get one general sample tube.
        now = datetime.now()
        sample = Sample(
            lab_id=order.lab_id,
            sample_code=generate_next_sample_code(db),
            order_id=order.id,
            patient_id=order.patient_id,
            visit_id=order.visit_id,
            specimen_type="General Specimen",
            container_type="Other",
            status="pending_collection",
            priority="routine",
            created_at=now,
            updated_at=now,
        )
        db.add(sample)
        db.flush()
        _record_event(
            db,
            sample=sample,
            from_status=None,
            to_status="pending_collection",
            user=current_user,
            notes=f"Generated from legacy order {order.order_code}.",
        )
        created_samples.append(sample)

    return created_samples


@router.get("", response_model=SampleListResponse)
def list_samples(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority_filter: Optional[str] = Query(default=None, alias="priority"),
    delayed_only: bool = Query(default=False),
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        _load_sample_query()
        .where(Sample.lab_id == current_user.lab_id)
        .order_by(Sample.created_at.desc(), Sample.id.desc())
    )

    if status_filter and status_filter != "all":
        stmt = stmt.where(Sample.status == status_filter)
    if priority_filter and priority_filter != "all":
        stmt = stmt.where(Sample.priority == priority_filter)

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = (
            stmt.join(Sample.patient)
            .join(Sample.order)
            .where(
                or_(
                    Sample.sample_code.ilike(pattern),
                    Sample.specimen_type.ilike(pattern),
                    Order.order_code.ilike(pattern),
                    Order.report_code.ilike(pattern),
                    Patient.patient_code.ilike(pattern),
                    Patient.full_name.ilike(pattern),
                    Patient.phone.ilike(pattern),
                )
            )
        )

    rows = db.scalars(stmt).all()
    now = datetime.now()
    items = [_to_sample_read(s, now=now) for s in rows]
    if delayed_only:
        items = [i for i in items if i.is_delayed]

    stats = _compute_stats(db, current_user.lab_id)
    return SampleListResponse(items=items, total=len(items), stats=stats)


@router.get("/pending-orders", response_model=list[SampleOrderCandidate])
def list_orders_without_samples(
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order_ids_with_samples = select(Sample.order_id).where(
        Sample.lab_id == current_user.lab_id
    )
    orders = db.scalars(
        select(Order)
        .options(
            joinedload(Order.patient),
            selectinload(Order.items),
        )
        .where(
            Order.lab_id == current_user.lab_id,
            Order.status != "approved",
            ~Order.id.in_(order_ids_with_samples),
        )
        .order_by(Order.created_at.asc(), Order.id.asc())
    ).all()

    return [
        SampleOrderCandidate(
            order_id=o.id,
            order_code=o.order_code,
            report_code=o.report_code,
            patient_code=o.patient.patient_code,
            patient_name=o.patient.full_name,
            status=o.status,
            item_count=len(o.items),
            test_names=[i.test_name_snapshot for i in o.items],
            created_at=o.created_at,
        )
        for o in orders
    ]


@router.get("/{sample_id}", response_model=SampleDetail)
def get_sample_detail(
    sample_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sample = db.scalar(
        _load_sample_query()
        .options(selectinload(Sample.events))
        .where(Sample.id == sample_id, Sample.lab_id == current_user.lab_id)
    )
    if sample is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sample not found."
        )
    base = _to_sample_read(sample)
    events = [SampleEventRead.model_validate(e) for e in sample.events]
    return SampleDetail(**base.model_dump(), events=events)


@router.post("", response_model=SampleDetail, status_code=status.HTTP_201_CREATED)
def create_sample(
    payload: SampleCreate,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == payload.order_id, Order.lab_id == current_user.lab_id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Order not found."
        )

    valid_item_ids = {item.id for item in order.items}
    selected_item_ids = list(dict.fromkeys(payload.order_item_ids))
    if any(iid not in valid_item_ids for iid in selected_item_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more order items do not belong to the specified order.",
        )

    now = datetime.now()
    sample = Sample(
        lab_id=current_user.lab_id,
        sample_code=generate_next_sample_code(db),
        order_id=order.id,
        patient_id=order.patient_id,
        visit_id=order.visit_id,
        specimen_type=payload.specimen_type,
        container_type=payload.container_type or infer_container_type(payload.specimen_type),
        status="pending_collection",
        priority=payload.priority,
        volume_ml=payload.volume_ml,
        storage_location=payload.storage_location,
        collection_notes=payload.collection_notes,
        created_at=now,
        updated_at=now,
    )
    db.add(sample)
    db.flush()

    for oi_id in selected_item_ids:
        db.add(
            SampleOrderItem(
                lab_id=current_user.lab_id,
                sample_id=sample.id,
                order_item_id=oi_id,
            )
        )

    _record_event(
        db,
        sample=sample,
        from_status=None,
        to_status="pending_collection",
        user=current_user,
        notes=payload.collection_notes or f"Manually registered for order {order.order_code}.",
    )
    record_audit_log(
        db,
        user=current_user,
        action="sample.create",
        entity_type="sample",
        entity_id=sample.sample_code,
        summary=f"Registered sample {sample.sample_code} ({sample.specimen_type}) for {order.order_code}.",
    )
    db.commit()
    return get_sample_detail(sample.id, current_user=current_user, db=db)


@router.post("/generate-for-order/{order_id}", response_model=SampleGenerateResult)
def generate_samples_for_order(
    order_id: int,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items).joinedload(OrderItem.test))
        .where(Order.id == order_id, Order.lab_id == current_user.lab_id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Order not found."
        )

    created = _generate_samples_for_order_obj(db, order, current_user)
    if created:
        record_audit_log(
            db,
            user=current_user,
            action="sample.generate",
            entity_type="order",
            entity_id=order.order_code,
            summary=f"Generated {len(created)} sample tube(s) for {order.order_code}.",
        )
    db.commit()

    if not created:
        return SampleGenerateResult(created_count=0, samples=[])

    created_ids = [s.id for s in created]
    loaded = db.scalars(
        _load_sample_query().where(Sample.id.in_(created_ids))
    ).all()
    return SampleGenerateResult(
        created_count=len(loaded),
        samples=[_to_sample_read(s) for s in loaded],
    )


@router.post("/sync-pending", response_model=SampleGenerateResult)
def sync_pending_orders_samples(
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    order_ids_with_samples = select(Sample.order_id).where(
        Sample.lab_id == current_user.lab_id
    )
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items).joinedload(OrderItem.test))
        .where(
            Order.lab_id == current_user.lab_id,
            Order.status != "approved",
            ~Order.id.in_(order_ids_with_samples),
        )
        .order_by(Order.created_at.asc(), Order.id.asc())
    ).all()

    all_created_ids: list[int] = []
    for order in orders:
        created = _generate_samples_for_order_obj(db, order, current_user)
        all_created_ids.extend(s.id for s in created)

    if all_created_ids:
        record_audit_log(
            db,
            user=current_user,
            action="sample.sync_pending",
            entity_type="sample",
            entity_id=None,
            summary=f"Auto-generated {len(all_created_ids)} sample tube(s) across {len(orders)} pending order(s).",
        )
    db.commit()

    if not all_created_ids:
        return SampleGenerateResult(created_count=0, samples=[])

    loaded = db.scalars(
        _load_sample_query().where(Sample.id.in_(all_created_ids))
    ).all()
    return SampleGenerateResult(
        created_count=len(loaded),
        samples=[_to_sample_read(s) for s in loaded],
    )


@router.patch("/{sample_id}/status", response_model=SampleDetail)
def update_sample_status(
    sample_id: int,
    payload: SampleStatusTransition,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician", "approver")
    ),
    db: Session = Depends(get_db),
):
    sample = db.get(Sample, sample_id)
    if sample is None or sample.lab_id != current_user.lab_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sample not found."
        )

    old_status = sample.status
    new_status = payload.status
    if new_status == old_status:
        return get_sample_detail(sample.id, current_user=current_user, db=db)

    allowed = ALLOWED_TRANSITIONS.get(old_status, set())
    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot transition sample from '{old_status}' to '{new_status}'.",
        )

    if new_status in ("in_processing", "completed") and current_user.role == "receptionist":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only laboratory technicians, approvers, or administrators can mark samples in processing or completed.",
        )

    if new_status == "rejected" and not payload.rejection_reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A rejection reason is required when rejecting a sample.",
        )

    now = datetime.now()
    sample.status = new_status
    sample.updated_at = now
    if payload.storage_location is not None:
        sample.storage_location = payload.storage_location
    if payload.volume_ml is not None:
        sample.volume_ml = payload.volume_ml

    if new_status == "collected":
        sample.collected_at = now
        sample.collected_by_id = current_user.id
        if payload.notes:
            sample.collection_notes = payload.notes
    elif new_status == "received":
        sample.collected_at = sample.collected_at or now
        sample.received_at = now
        sample.received_by_id = current_user.id
    elif new_status == "in_processing":
        sample.received_at = sample.received_at or now
        sample.processing_started_at = now
        sample.processed_by_id = current_user.id
    elif new_status == "completed":
        sample.processing_started_at = sample.processing_started_at or now
        sample.completed_at = now
        sample.processed_by_id = sample.processed_by_id or current_user.id
    elif new_status == "rejected":
        sample.rejected_at = now
        sample.rejected_by_id = current_user.id
        sample.rejection_reason = payload.rejection_reason

    event_note = payload.rejection_reason if new_status == "rejected" else payload.notes
    _record_event(
        db,
        sample=sample,
        from_status=old_status,
        to_status=new_status,
        user=current_user,
        notes=event_note,
    )
    record_audit_log(
        db,
        user=current_user,
        action=f"sample.status.{new_status}",
        entity_type="sample",
        entity_id=sample.sample_code,
        summary=(
            f"Changed {sample.sample_code} from '{old_status}' to '{new_status}'"
            + (f" (reason: {payload.rejection_reason})." if payload.rejection_reason else ".")
        ),
    )
    db.commit()
    return get_sample_detail(sample.id, current_user=current_user, db=db)


@router.post("/{sample_id}/recollect", response_model=SampleDetail, status_code=status.HTTP_201_CREATED)
def recollect_sample(
    sample_id: int,
    payload: SampleRecollectRequest,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    original = db.scalar(
        select(Sample)
        .options(selectinload(Sample.item_links))
        .where(Sample.id == sample_id, Sample.lab_id == current_user.lab_id)
    )
    if original is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Original sample not found."
        )
    if original.status != "rejected":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recollection can only be requested for a rejected sample.",
        )

    now = datetime.now()
    new_sample = Sample(
        lab_id=original.lab_id,
        sample_code=generate_next_sample_code(db),
        order_id=original.order_id,
        patient_id=original.patient_id,
        visit_id=original.visit_id,
        specimen_type=original.specimen_type,
        container_type=payload.container_type or original.container_type,
        status="pending_collection",
        priority=payload.priority,
        collection_notes=payload.notes or f"Recollection for rejected sample {original.sample_code}.",
        is_recollection=True,
        parent_sample_id=original.id,
        created_at=now,
        updated_at=now,
    )
    db.add(new_sample)
    db.flush()

    for link in original.item_links:
        db.add(
            SampleOrderItem(
                lab_id=original.lab_id,
                sample_id=new_sample.id,
                order_item_id=link.order_item_id,
            )
        )

    _record_event(
        db,
        sample=new_sample,
        from_status=None,
        to_status="pending_collection",
        user=current_user,
        notes=f"Recollection created from rejected sample {original.sample_code}.",
    )
    record_audit_log(
        db,
        user=current_user,
        action="sample.recollect",
        entity_type="sample",
        entity_id=new_sample.sample_code,
        summary=f"Created recollection sample {new_sample.sample_code} replacing rejected {original.sample_code}.",
    )
    db.commit()
    return get_sample_detail(new_sample.id, current_user=current_user, db=db)
