"""Database tables (SQLAlchemy models).

Each class below is one table. Each attribute is one column.

For this first step we only have the tables the dashboard needs:
    patients  - people who come to the lab
    tests     - the catalogue of tests the lab offers
    orders    - a test order created for a patient

Later steps will add more tables (test parameters, order items, results,
payments). Each one is added only when its feature is built.
"""

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# The stages a test order goes through. An order is "pending" until it is approved.
ORDER_STATUSES = ("booked", "draft", "reviewed", "approved")


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Human-friendly ID shown to staff, e.g. "P-0001".
    patient_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), index=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    gender: Mapped[str] = mapped_column(String(10))
    phone: Mapped[str] = mapped_column(String(20), index=True)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    orders: Mapped[List["Order"]] = relationship(back_populates="patient")


class Test(Base):
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # e.g. "CBC"
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[Optional[str]] = mapped_column(String(60))
    # Parameters, units, reference ranges and price are added in the Test Management step.


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_code: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # e.g. "ORD-0001"
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="booked", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    patient: Mapped["Patient"] = relationship(back_populates="orders")
    # The list of tests inside an order (order items) is added in the Test Booking step.
