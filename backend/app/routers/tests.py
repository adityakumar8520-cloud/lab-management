"""Configurable test catalogue, parameters, and biological reference intervals."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import ReferenceInterval, StaffUser, Test, TestParameter
from ..schemas import (
    ReferenceIntervalCreate,
    ReferenceIntervalRead,
    ReferenceIntervalUpdate,
    TestCreate,
    TestDetail,
    TestParameterCreate,
    TestParameterRead,
    TestParameterUpdate,
    TestRead,
    TestUpdate,
)
from ..security import get_current_user, record_audit_log, require_roles

router = APIRouter(prefix="/api/tests", tags=["tests"])


def _to_test_read(test: Test) -> TestRead:
    return TestRead(
        id=test.id,
        code=test.code,
        name=test.name,
        category=test.category,
        department=test.department or test.category or "OTHER",
        price=float(test.price or 0.0),
        specimen_type=test.specimen_type,
        report_format=test.report_format or "standard",
        display_order=test.display_order or 100,
        is_active=True if test.is_active is None else bool(test.is_active),
        parameter_count=len(test.parameters),
    )


@router.get("", response_model=list[TestRead])
def list_tests(
    q: Optional[str] = Query(default=None),
    department: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Test)
        .options(selectinload(Test.parameters))
        .where(Test.lab_id == current_user.lab_id)
        .order_by(Test.display_order.asc(), Test.name.asc())
    )
    if active_only:
        stmt = stmt.where(Test.is_active.is_(True))
    if department and department.upper() != "ALL":
        stmt = stmt.where(Test.department == department)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Test.code.ilike(pattern),
                Test.name.ilike(pattern),
                Test.department.ilike(pattern),
            )
        )
    tests = db.scalars(stmt).all()
    return [_to_test_read(t) for t in tests]


@router.get("/{test_id}", response_model=TestDetail)
def get_test_detail(
    test_id: int,
    current_user: StaffUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    test = db.scalar(
        select(Test)
        .options(
            selectinload(Test.parameters).selectinload(TestParameter.reference_intervals)
        )
        .where(Test.id == test_id, Test.lab_id == current_user.lab_id)
    )
    if test is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found.")

    base = _to_test_read(test)
    return TestDetail(
        **base.model_dump(),
        parameters=[TestParameterRead.model_validate(p) for p in test.parameters],
    )


@router.post("", response_model=TestDetail, status_code=status.HTTP_201_CREATED)
def create_test(
    payload: TestCreate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(Test).where(
            Test.lab_id == current_user.lab_id,
            func.upper(Test.code) == payload.code,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Test code '{payload.code}' already exists.",
        )

    now = datetime.now()
    test = Test(
        lab_id=current_user.lab_id,
        code=payload.code,
        name=payload.name,
        category=payload.department,
        department=payload.department,
        price=payload.price,
        specimen_type=payload.specimen_type,
        report_format=payload.report_format,
        display_order=payload.display_order,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(test)
    db.flush()

    record_audit_log(
        db,
        user=current_user,
        action="test.create",
        entity_type="test",
        entity_id=test.code,
        summary=f"Added test {test.name} ({test.code}) in {test.department}.",
    )
    db.commit()
    return get_test_detail(test.id, current_user=current_user, db=db)


@router.patch("/{test_id}", response_model=TestDetail)
def update_test(
    test_id: int,
    payload: TestUpdate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    test = db.get(Test, test_id)
    if test is None or test.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(test, field, value)
    if "department" in updates:
        test.category = updates["department"]
    test.updated_at = datetime.now()

    record_audit_log(
        db,
        user=current_user,
        action="test.update",
        entity_type="test",
        entity_id=test.code,
        summary=f"Updated test {test.code} (active={test.is_active}, price={test.price}).",
    )
    db.commit()
    return get_test_detail(test.id, current_user=current_user, db=db)


@router.post(
    "/{test_id}/parameters",
    response_model=TestParameterRead,
    status_code=status.HTTP_201_CREATED,
)
def add_test_parameter(
    test_id: int,
    payload: TestParameterCreate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    test = db.get(Test, test_id)
    if test is None or test.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found.")

    param = TestParameter(
        lab_id=current_user.lab_id,
        test_id=test.id,
        parameter_code=payload.parameter_code.strip().upper(),
        parameter_name=payload.parameter_name.strip(),
        group_name=payload.group_name,
        display_order=payload.display_order,
        result_type=payload.result_type,
        unit=payload.unit,
        specimen_type=payload.specimen_type or test.specimen_type,
        testing_method=payload.testing_method,
        notes=payload.notes,
        is_enabled=payload.is_enabled,
    )
    db.add(param)
    db.flush()

    record_audit_log(
        db,
        user=current_user,
        action="test_parameter.create",
        entity_type="test_parameter",
        entity_id=f"{test.code}:{param.parameter_code}",
        summary=f"Added parameter {param.parameter_name} to {test.code}.",
    )
    db.commit()
    db.refresh(param)
    return TestParameterRead.model_validate(param)


@router.patch("/parameters/{parameter_id}", response_model=TestParameterRead)
def update_test_parameter(
    parameter_id: int,
    payload: TestParameterUpdate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    param = db.scalar(
        select(TestParameter)
        .options(selectinload(TestParameter.reference_intervals))
        .where(
            TestParameter.id == parameter_id,
            TestParameter.lab_id == current_user.lab_id,
        )
    )
    if param is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parameter not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(param, field, value)

    record_audit_log(
        db,
        user=current_user,
        action="test_parameter.update",
        entity_type="test_parameter",
        entity_id=param.parameter_code,
        summary=f"Updated parameter {param.parameter_name} (unit={param.unit}, enabled={param.is_enabled}).",
    )
    db.commit()
    db.refresh(param)
    return TestParameterRead.model_validate(param)


@router.post(
    "/parameters/{parameter_id}/intervals",
    response_model=ReferenceIntervalRead,
    status_code=status.HTTP_201_CREATED,
)
def add_reference_interval(
    parameter_id: int,
    payload: ReferenceIntervalCreate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    param = db.get(TestParameter, parameter_id)
    if param is None or param.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parameter not found.")

    if (
        payload.lower_limit is not None
        and payload.upper_limit is not None
        and payload.lower_limit > payload.upper_limit
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lower reference limit cannot exceed upper reference limit.",
        )

    interval = ReferenceInterval(
        lab_id=current_user.lab_id,
        parameter_id=param.id,
        gender=payload.gender,
        age_min_years=payload.age_min_years,
        age_max_years=payload.age_max_years,
        sample_type=payload.sample_type,
        testing_method=payload.testing_method,
        effective_date=payload.effective_date,
        lower_limit=payload.lower_limit,
        upper_limit=payload.upper_limit,
        critical_low=payload.critical_low,
        critical_high=payload.critical_high,
        text_interval=payload.text_interval,
        notes=payload.notes,
        is_active=True,
    )
    db.add(interval)
    db.flush()

    record_audit_log(
        db,
        user=current_user,
        action="reference_interval.create",
        entity_type="reference_interval",
        entity_id=str(interval.id),
        summary=f"Configured reference interval for {param.parameter_name} ({interval.gender}).",
    )
    db.commit()
    db.refresh(interval)
    return ReferenceIntervalRead.model_validate(interval)


@router.patch("/intervals/{interval_id}", response_model=ReferenceIntervalRead)
def update_reference_interval(
    interval_id: int,
    payload: ReferenceIntervalUpdate,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    interval = db.get(ReferenceInterval, interval_id)
    if interval is None or interval.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interval not found.")

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(interval, field, value)

    if (
        interval.lower_limit is not None
        and interval.upper_limit is not None
        and interval.lower_limit > interval.upper_limit
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lower reference limit cannot exceed upper reference limit.",
        )

    record_audit_log(
        db,
        user=current_user,
        action="reference_interval.update",
        entity_type="reference_interval",
        entity_id=str(interval.id),
        summary=f"Updated reference interval #{interval.id}.",
    )
    db.commit()
    db.refresh(interval)
    return ReferenceIntervalRead.model_validate(interval)


@router.delete("/intervals/{interval_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reference_interval(
    interval_id: int,
    current_user: StaffUser = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    interval = db.get(ReferenceInterval, interval_id)
    if interval is None or interval.lab_id != current_user.lab_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interval not found.")
    db.delete(interval)
    record_audit_log(
        db,
        user=current_user,
        action="reference_interval.delete",
        entity_type="reference_interval",
        entity_id=str(interval_id),
        summary=f"Deleted reference interval #{interval_id}.",
    )
    db.commit()
