"""Dashboard endpoint.

A "router" groups related API routes. Each feature we add later
(patients, tests, orders, ...) will get its own router file like this one.
"""

from datetime import date, datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Order, Patient, Test
from ..schemas import DashboardStats

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db)):
    """Return the four numbers shown at the top of the dashboard."""
    start_of_today = datetime.combine(date.today(), time.min)

    total_patients = db.scalar(select(func.count()).select_from(Patient))

    todays_patients = db.scalar(
        select(func.count()).select_from(Patient).where(Patient.created_at >= start_of_today)
    )

    # "Total tests" = how many tests exist in the lab's test catalogue.
    total_tests = db.scalar(select(func.count()).select_from(Test))

    # "Pending reports" = orders that are not yet approved.
    pending_reports = db.scalar(
        select(func.count()).select_from(Order).where(Order.status != "approved")
    )

    return DashboardStats(
        total_patients=total_patients or 0,
        todays_patients=todays_patients or 0,
        total_tests=total_tests or 0,
        pending_reports=pending_reports or 0,
    )
