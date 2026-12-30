"""Dashboard endpoints (summary stats + full database-driven overview)."""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..models import ORDER_STATUSES, Order, Patient, PatientVisit, Payment, StaffUser, Test
from ..schemas import (
    DailyRegistrationPoint,
    DashboardOverview,
    DashboardOverviewStats,
    DashboardStats,
    OperationalAlert,
    OrderStatusCount,
    RecentOrderItem,
    RecentPatientItem,
    TestStatisticItem,
)
from ..security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the four summary numbers (kept backwards-compatible)."""
    start_of_today = datetime.combine(date.today(), time.min)
    lab_id = current_user.lab_id

    total_patients = db.scalar(
        select(func.count()).select_from(Patient).where(Patient.lab_id == lab_id)
    )
    todays_patients = db.scalar(
        select(func.count())
        .select_from(Patient)
        .where(Patient.lab_id == lab_id, Patient.created_at >= start_of_today)
    )
    total_tests = db.scalar(
        select(func.count())
        .select_from(Test)
        .where(Test.lab_id == lab_id, Test.is_active.is_(True))
    )
    pending_reports = db.scalar(
        select(func.count())
        .select_from(Order)
        .where(
            Order.lab_id == lab_id,
            ~Order.status.in_(("approved", "report_generated")),
        )
    )

    return DashboardStats(
        total_patients=total_patients or 0,
        todays_patients=todays_patients or 0,
        total_tests=total_tests or 0,
        pending_reports=pending_reports or 0,
    )


@router.get("/overview", response_model=DashboardOverview)
def get_dashboard_overview(
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return all dashboard KPIs, lists, charts, and alerts from real database rows."""
    today = date.today()
    start_of_today = datetime.combine(today, time.min)
    lab_id = current_user.lab_id

    total_patients = (
        db.scalar(select(func.count()).select_from(Patient).where(Patient.lab_id == lab_id))
        or 0
    )
    todays_registrations = (
        db.scalar(
            select(func.count())
            .select_from(Patient)
            .where(Patient.lab_id == lab_id, Patient.created_at >= start_of_today)
        )
        or 0
    )
    todays_visits = (
        db.scalar(
            select(func.count())
            .select_from(PatientVisit)
            .where(PatientVisit.lab_id == lab_id, PatientVisit.visit_date >= start_of_today)
        )
        or 0
    )
    total_tests = (
        db.scalar(
            select(func.count())
            .select_from(Test)
            .where(Test.lab_id == lab_id, Test.is_active.is_(True))
        )
        or 0
    )
    total_orders_booked = (
        db.scalar(select(func.count()).select_from(Order).where(Order.lab_id == lab_id)) or 0
    )
    todays_revenue = float(
        db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0.0)).where(
                Payment.lab_id == lab_id, Payment.paid_at >= start_of_today
            )
        )
        or 0.0
    )
    pending_payments = float(
        db.scalar(
            select(
                func.coalesce(func.sum(Order.total_amount - Order.paid_amount), 0.0)
            ).where(Order.lab_id == lab_id, Order.total_amount > Order.paid_amount)
        )
        or 0.0
    )

    status_rows = db.execute(
        select(Order.status, func.count())
        .where(Order.lab_id == lab_id)
        .group_by(Order.status)
    ).all()
    status_map = {status: count for status, count in status_rows}

    samples_awaiting_processing = status_map.get("booked", 0)
    results_awaiting_review = status_map.get("draft", 0)
    reports_awaiting_approval = status_map.get("reviewed", 0)
    completed_reports = status_map.get("approved", 0) + status_map.get("report_generated", 0)

    recent_patients = db.scalars(
        select(Patient)
        .options(selectinload(Patient.visits))
        .where(Patient.lab_id == lab_id)
        .order_by(Patient.created_at.desc(), Patient.id.desc())
        .limit(6)
    ).all()
    recent_registrations = [
        RecentPatientItem(
            id=p.id,
            patient_code=p.patient_code,
            full_name=p.full_name,
            phone=p.phone,
            gender=p.gender,
            created_at=p.created_at,
            visit_count=len(p.visits),
        )
        for p in recent_patients
    ]

    recent_order_rows = db.scalars(
        select(Order)
        .options(joinedload(Order.patient))
        .where(Order.lab_id == lab_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(6)
    ).all()
    recent_orders = [
        RecentOrderItem(
            id=o.id,
            order_code=o.order_code,
            patient_id=o.patient_id,
            patient_code=o.patient.patient_code,
            patient_name=o.patient.full_name,
            status=o.status,
            created_at=o.created_at,
        )
        for o in recent_order_rows
    ]

    pending_order_rows = db.scalars(
        select(Order)
        .options(joinedload(Order.patient))
        .where(
            Order.lab_id == lab_id,
            ~Order.status.in_(("approved", "report_generated")),
        )
        .order_by(Order.created_at.asc(), Order.id.asc())
        .limit(8)
    ).all()
    pending_work = [
        RecentOrderItem(
            id=o.id,
            order_code=o.order_code,
            patient_id=o.patient_id,
            patient_code=o.patient.patient_code,
            patient_name=o.patient.full_name,
            status=o.status,
            created_at=o.created_at,
        )
        for o in pending_order_rows
    ]

    seven_days_ago = datetime.combine(today - timedelta(days=6), time.min)
    recent_patient_dates = db.scalars(
        select(Patient.created_at).where(
            Patient.lab_id == lab_id, Patient.created_at >= seven_days_ago
        )
    ).all()
    recent_visit_dates = db.scalars(
        select(PatientVisit.visit_date).where(
            PatientVisit.lab_id == lab_id, PatientVisit.visit_date >= seven_days_ago
        )
    ).all()

    reg_by_day: dict[date, int] = {}
    for dt in recent_patient_dates:
        reg_by_day[dt.date()] = reg_by_day.get(dt.date(), 0) + 1

    visit_by_day: dict[date, int] = {}
    for dt in recent_visit_dates:
        visit_by_day[dt.date()] = visit_by_day.get(dt.date(), 0) + 1

    daily_registrations = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        daily_registrations.append(
            DailyRegistrationPoint(
                date=day.isoformat(),
                label=day.strftime("%d %b"),
                registrations=reg_by_day.get(day, 0),
                visits=visit_by_day.get(day, 0),
            )
        )

    category_rows = db.execute(
        select(func.coalesce(Test.department, Test.category, "OTHER"), func.count())
        .where(Test.lab_id == lab_id, Test.is_active.is_(True))
        .group_by(func.coalesce(Test.department, Test.category, "OTHER"))
        .order_by(func.count().desc())
    ).all()
    test_statistics = [
        TestStatisticItem(category=cat, test_count=cnt) for cat, cnt in category_rows
    ]

    order_status_breakdown = [
        OrderStatusCount(status=status_name, count=status_map.get(status_name, 0))
        for status_name in ORDER_STATUSES
    ]

    alerts: list[OperationalAlert] = []
    stale_cutoff = datetime.now() - timedelta(hours=24)
    stale_pending = (
        db.scalar(
            select(func.count())
            .select_from(Order)
            .where(
                Order.lab_id == lab_id,
                ~Order.status.in_(("approved", "report_generated")),
                Order.created_at < stale_cutoff,
            )
        )
        or 0
    )
    if stale_pending > 0:
        alerts.append(
            OperationalAlert(
                severity="urgent",
                title=f"{stale_pending} order(s) pending over 24 hours",
                detail="Review pending work queue and prioritize overdue orders.",
            )
        )
    if reports_awaiting_approval > 0:
        alerts.append(
            OperationalAlert(
                severity="warning",
                title=f"{reports_awaiting_approval} report(s) awaiting pathologist approval",
                detail="Reviewed results are waiting for authorized sign-off.",
            )
        )
    if samples_awaiting_processing > 0:
        alerts.append(
            OperationalAlert(
                severity="info",
                title=f"{samples_awaiting_processing} booked order(s) awaiting processing",
                detail="Orders are queued in booked status for sample workflow.",
            )
        )
    if not alerts:
        alerts.append(
            OperationalAlert(
                severity="info",
                title="All current orders are up to date",
                detail="No overdue or unapproved orders require urgent action.",
            )
        )

    return DashboardOverview(
        stats=DashboardOverviewStats(
            total_patients=total_patients,
            todays_registrations=todays_registrations,
            todays_visits=todays_visits,
            total_tests=total_tests,
            total_orders_booked=total_orders_booked,
            samples_awaiting_processing=samples_awaiting_processing,
            results_awaiting_review=results_awaiting_review,
            reports_awaiting_approval=reports_awaiting_approval,
            completed_reports=completed_reports,
            todays_revenue=round(todays_revenue, 2),
            pending_payments=round(pending_payments, 2),
        ),
        recent_registrations=recent_registrations,
        recent_orders=recent_orders,
        pending_work=pending_work,
        daily_registrations=daily_registrations,
        test_statistics=test_statistics,
        order_status_breakdown=order_status_breakdown,
        alerts=alerts,
    )
