"""Orders, reports queue, status transitions (review/approve), and billing payments."""

from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import (
    Doctor,
    Order,
    OrderItem,
    Patient,
    PatientVisit,
    Payment,
    StaffUser,
    Test,
)
from ..schemas import (
    OrderCreatePayload,
    OrderItemRead,
    OrderListResponse,
    OrderReportRow,
    OrderStatusUpdate,
    PaymentCreate,
    PaymentRead,
)
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/orders", tags=["orders"])


def generate_next_order_code(db: Session) -> str:
    codes = db.scalars(select(Order.order_code)).all()
    max_num = 0
    for code in codes:
        if code and code.startswith("ORD-"):
            suffix = code.split("-", 1)[1]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"ORD-{max_num + 1:04d}"


def generate_next_report_code(db: Session) -> str:
    year = date.today().year
    codes = db.scalars(select(Order.report_code)).all()
    max_seq = 0
    for code in codes:
        if code and "-" in code:
            tail = code.rsplit("-", 1)[-1]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"LP-R-{year}-{max_seq + 1:06d}"


def create_order_for_visit(
    db: Session,
    *,
    lab_id: int,
    patient_id: int,
    visit_id: int,
    doctor_id: Optional[int],
    test_ids: list[int],
    discount_amount: float = 0.0,
) -> Order:
    """Create a multi-test Order + unique Report ID + OrderItem snapshots."""
    unique_test_ids = list(dict.fromkeys(test_ids))
    if not unique_test_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select at least one test to create an order.",
        )

    tests = db.scalars(
        select(Test).where(
            Test.lab_id == lab_id,
            Test.id.in_(unique_test_ids),
            Test.is_active.is_(True),
        )
    ).all()
    test_map = {t.id: t for t in tests}
    if len(test_map) != len(unique_test_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more selected tests are invalid or deactivated.",
        )

    now = datetime.now()
    ordered_tests = [test_map[tid] for tid in unique_test_ids]
    gross_total = sum(float(t.price or 0.0) for t in ordered_tests)
    net_total = max(0.0, gross_total - float(discount_amount or 0.0))

    order = Order(
        lab_id=lab_id,
        order_code=generate_next_order_code(db),
        report_code=generate_next_report_code(db),
        patient_id=patient_id,
        visit_id=visit_id,
        doctor_id=doctor_id,
        status="booked",
        total_amount=net_total,
        discount_amount=float(discount_amount or 0.0),
        paid_amount=0.0,
        payment_status="paid" if net_total == 0 else "unpaid",
        created_at=now,
    )
    db.add(order)
    db.flush()

    for t in ordered_tests:
        db.add(
            OrderItem(
                lab_id=lab_id,
                order_id=order.id,
                test_id=t.id,
                test_code_snapshot=t.code,
                test_name_snapshot=t.name,
                department_snapshot=t.department or t.category or "OTHER",
                price_snapshot=float(t.price or 0.0),
                status="booked",
                created_at=now,
            )
        )

    return order


def _to_order_row(order: Order) -> OrderReportRow:
    doc_name = "Walk-in / Self-referred"
    if order.doctor is not None:
        doc_name = order.doctor.full_name
    elif order.visit and order.visit.doctor is not None:
        doc_name = order.visit.doctor.full_name
    elif order.visit and order.visit.referring_doctor:
        doc_name = order.visit.referring_doctor
    elif order.patient and order.patient.referring_doctor:
        doc_name = order.patient.referring_doctor

    test_names = [item.test_name_snapshot for item in order.items]
    total_amt = float(order.total_amount or 0.0)
    paid_amt = float(order.paid_amount or 0.0)
    balance_amt = max(0.0, total_amt - paid_amt)

    return OrderReportRow(
        id=order.id,
        order_code=order.order_code,
        report_code=order.report_code,
        patient_id=order.patient_id,
        patient_code=order.patient.patient_code,
        patient_name=order.patient.full_name,
        patient_phone=order.patient.phone,
        visit_id=order.visit_id,
        visit_code=order.visit.visit_code if order.visit else None,
        referring_doctor=doc_name,
        test_names=test_names,
        status=order.status,
        total_amount=total_amt,
        paid_amount=paid_amt,
        balance_amount=balance_amt,
        payment_status=order.payment_status or "unpaid",
        result_entered_at=order.result_entered_at,
        reviewed_at=order.reviewed_at,
        approved_at=order.approved_at,
        created_at=order.created_at,
        items=[OrderItemRead.model_validate(i) for i in order.items],
    )


@router.get("", response_model=OrderListResponse)
def list_orders(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    filter_mode: Optional[str] = Query(default=None, alias="filter"),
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
        if status_filter in ("approved", "completed"):
            stmt = stmt.where(Order.status.in_(("approved", "report_generated")))
        else:
            stmt = stmt.where(Order.status == status_filter)

    if filter_mode == "overdue":
        cutoff = datetime.now() - timedelta(hours=24)
        stmt = stmt.where(
            ~Order.status.in_(("approved", "report_generated")),
            Order.created_at < cutoff,
        )
    elif filter_mode == "today":
        start_of_today = datetime.combine(date.today(), time.min)
        stmt = stmt.where(Order.created_at >= start_of_today)
    elif filter_mode == "pending_payment":
        stmt = stmt.where(Order.total_amount > Order.paid_amount)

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

    rows = db.scalars(stmt).all()
    items = [_to_order_row(o) for o in rows]
    return OrderListResponse(items=items, total=len(items))


@router.get("/{order_id}", response_model=OrderReportRow)
def get_order_detail(
    order_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = db.scalar(
        select(Order)
        .options(
            joinedload(Order.patient),
            joinedload(Order.doctor),
            joinedload(Order.visit).joinedload(PatientVisit.doctor),
            selectinload(Order.items),
        )
        .where(Order.id == order_id, Order.lab_id == current_user.lab_id)
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return _to_order_row(order)


@router.post("", response_model=OrderReportRow, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreatePayload,
    current_user: StaffUser = Depends(
        require_roles("administrator", "receptionist", "technician")
    ),
    db: Session = Depends(get_db),
):
    patient = db.get(Patient, payload.patient_id)
    visit = db.get(PatientVisit, payload.visit_id)
    if (
        patient is None
        or patient.lab_id != current_user.lab_id
        or visit is None
        or visit.patient_id != patient.id
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient or visit not found.")

    doctor_id = payload.doctor_id if payload.doctor_id is not None else visit.doctor_id
    if doctor_id is not None:
        doc = db.get(Doctor, doctor_id)
        if doc is None or doc.lab_id != current_user.lab_id or not doc.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Selected referring doctor is invalid or inactive.",
            )

    order = create_order_for_visit(
        db,
        lab_id=current_user.lab_id,
        patient_id=patient.id,
        visit_id=visit.id,
        doctor_id=doctor_id,
        test_ids=payload.test_ids,
        discount_amount=payload.discount_amount,
    )
    record_audit_log(
        db,
        user=current_user,
        action="order.create",
        entity_type="order",
        entity_id=order.report_code,
        summary=f"Created order {order.order_code} ({order.report_code}) for {patient.patient_code}.",
    )
    db.commit()
    return get_order_detail(order.id, current_user=current_user, db=db)


@router.patch("/{order_id}/status", response_model=OrderReportRow)
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_id)
    if order is None or order.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if payload.status == "approved":
        if current_user.role not in ("administrator", "approver"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an Authorized Approver or Administrator can approve reports.",
            )
    elif current_user.role not in ("administrator", "technician", "approver"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only laboratory technicians, approvers, or administrators can update workflow status.",
        )

    now = datetime.now()
    order.status = payload.status
    if payload.status == "draft":
        order.result_entered_at = order.result_entered_at or now
    elif payload.status == "reviewed":
        order.result_entered_at = order.result_entered_at or now
        order.reviewed_at = now
    elif payload.status == "approved":
        order.result_entered_at = order.result_entered_at or now
        order.reviewed_at = order.reviewed_at or now
        order.approved_at = now
        order.approved_by_id = current_user.id

    record_audit_log(
        db,
        user=current_user,
        action=f"order.status.{payload.status}",
        entity_type="order",
        entity_id=order.report_code or order.order_code,
        summary=f"Changed {order.order_code} status to '{payload.status}'.",
    )
    db.commit()
    return get_order_detail(order.id, current_user=current_user, db=db)


@router.get("/{order_id}/payments", response_model=list[PaymentRead])
def list_order_payments(
    order_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_id)
    if order is None or order.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    payments = db.scalars(
        select(Payment)
        .where(Payment.order_id == order_id)
        .order_by(Payment.paid_at.desc())
    ).all()
    return [PaymentRead.model_validate(p) for p in payments]


@router.post("/{order_id}/payments", response_model=OrderReportRow)
def record_payment(
    order_id: int,
    payload: PaymentCreate,
    current_user: StaffUser = Depends(require_roles("administrator", "receptionist")),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_id)
    if order is None or order.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    balance = max(0.0, float(order.total_amount or 0.0) - float(order.paid_amount or 0.0))
    if balance <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This order is already fully paid.",
        )
    if payload.amount > balance + 0.01:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment amount exceeds remaining balance (INR {balance:.2f}).",
        )

    payment = Payment(
        lab_id=current_user.lab_id,
        order_id=order.id,
        amount=round(payload.amount, 2),
        payment_method=payload.payment_method,
        reference_no=payload.reference_no,
        notes=payload.notes,
        received_by_id=current_user.id,
        paid_at=datetime.now(),
    )
    db.add(payment)

    order.paid_amount = round(float(order.paid_amount or 0.0) + payload.amount, 2)
    if order.paid_amount >= float(order.total_amount or 0.0):
        order.payment_status = "paid"
    elif order.paid_amount > 0:
        order.payment_status = "partial"

    record_audit_log(
        db,
        user=current_user,
        action="billing.payment",
        entity_type="order",
        entity_id=order.order_code,
        summary=f"Recorded {payload.payment_method} payment of INR {payload.amount:.2f} for {order.order_code}.",
    )
    db.commit()
    return get_order_detail(order.id, current_user=current_user, db=db)
