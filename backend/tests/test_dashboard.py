"""Tests for dashboard stats and overview endpoints."""

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import LabSetting, Order, Patient, PatientVisit, StaffUser, Test
from app.security import create_access_token, hash_password


class DashboardApiTests(unittest.TestCase):
    """Verify health check and database-backed dashboard statistics and overview."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_lab.db"
        self.engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        self.TestingSessionLocal = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

        with self.TestingSessionLocal() as db:
            db.add(LabSetting(id=1, lab_code="LAB-0001", lab_name="Test Lab"))
            admin = StaffUser(
                lab_id=1,
                staff_code="STF-0001",
                username="admin",
                full_name="Test Admin",
                role="administrator",
                password_hash=hash_password("Admin@123"),
                is_active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            self.headers = {"Authorization": f"Bearer {create_access_token(admin)}"}

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_health_endpoint(self) -> None:
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_dashboard_requires_authentication(self) -> None:
        response = self.client.get("/api/dashboard/stats")
        self.assertEqual(response.status_code, 401)

    def test_dashboard_stats_and_overview_reflect_database_records(self) -> None:
        now = datetime.now()
        with self.TestingSessionLocal() as db:
            p1 = Patient(
                lab_id=1,
                patient_code="P-0001",
                full_name="Test Patient One",
                date_of_birth=date(1992, 1, 10),
                age_years=34,
                gender="Male",
                phone="9000000101",
                created_at=now,
            )
            p2 = Patient(
                lab_id=1,
                patient_code="P-0002",
                full_name="Test Patient Two",
                date_of_birth=date(1988, 5, 20),
                age_years=38,
                gender="Female",
                phone="9000000102",
                created_at=now - timedelta(days=2),
            )
            t1 = Test(lab_id=1, code="CBC", name="Complete Blood Count", category="Hematology")
            t2 = Test(lab_id=1, code="TSH", name="Thyroid Stimulating Hormone", category="Endocrinology")
            db.add_all([p1, p2, t1, t2])
            db.flush()

            v1 = PatientVisit(
                lab_id=1,
                visit_code="VIS-0001",
                patient_id=p1.id,
                visit_date=now,
                visit_type="Walk-in",
                created_at=now,
            )
            v2 = PatientVisit(
                lab_id=1,
                visit_code="VIS-0002",
                patient_id=p2.id,
                visit_date=now - timedelta(days=2),
                visit_type="Walk-in",
                created_at=now - timedelta(days=2),
            )
            db.add_all([v1, v2])
            db.flush()

            db.add_all(
                [
                    Order(
                        lab_id=1,
                        order_code="ORD-0001",
                        patient_id=p1.id,
                        visit_id=v1.id,
                        status="booked",
                        created_at=now,
                    ),
                    Order(
                        lab_id=1,
                        order_code="ORD-0002",
                        patient_id=p2.id,
                        visit_id=v2.id,
                        status="reviewed",
                        created_at=now - timedelta(days=2),
                    ),
                    Order(
                        lab_id=1,
                        order_code="ORD-0003",
                        patient_id=p2.id,
                        visit_id=v2.id,
                        status="approved",
                        created_at=now - timedelta(days=2),
                    ),
                ]
            )
            db.commit()

        stats_res = self.client.get("/api/dashboard/stats", headers=self.headers)
        self.assertEqual(stats_res.status_code, 200)
        self.assertEqual(
            stats_res.json(),
            {
                "total_patients": 2,
                "todays_patients": 1,
                "total_tests": 2,
                "pending_reports": 2,
            },
        )

        overview_res = self.client.get("/api/dashboard/overview", headers=self.headers)
        self.assertEqual(overview_res.status_code, 200)
        overview = overview_res.json()
        self.assertEqual(overview["stats"]["total_patients"], 2)
        self.assertEqual(overview["stats"]["todays_registrations"], 1)
        self.assertEqual(overview["stats"]["todays_visits"], 1)
        self.assertEqual(overview["stats"]["total_orders_booked"], 3)
        self.assertEqual(overview["stats"]["samples_awaiting_processing"], 1)
        self.assertEqual(overview["stats"]["reports_awaiting_approval"], 1)
        self.assertEqual(overview["stats"]["completed_reports"], 1)
        self.assertEqual(len(overview["recent_registrations"]), 2)
        self.assertEqual(len(overview["pending_work"]), 2)
        self.assertEqual(len(overview["daily_registrations"]), 7)
        self.assertTrue(any(a["severity"] == "urgent" for a in overview["alerts"]))


if __name__ == "__main__":
    unittest.main()
