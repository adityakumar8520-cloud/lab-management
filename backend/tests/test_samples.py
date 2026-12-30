"""Phase 2 tests for Sample Management & Tracking endpoints."""

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import (
    LabSetting,
    Order,
    OrderItem,
    Patient,
    PatientVisit,
    Sample,
    StaffUser,
    Test,
)
from app.security import create_access_token, hash_password


class SampleManagementApiTests(unittest.TestCase):
    """Verify sample generation, lifecycle tracking, rejection, recollection, and RBAC."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_samples.db"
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
            receptionist = StaffUser(
                lab_id=1,
                staff_code="STF-0002",
                username="desk",
                full_name="Front Desk",
                role="receptionist",
                password_hash=hash_password("Desk@123"),
                is_active=True,
            )
            technician = StaffUser(
                lab_id=1,
                staff_code="STF-0003",
                username="tech",
                full_name="Lab Tech",
                role="technician",
                password_hash=hash_password("Tech@123"),
                is_active=True,
            )
            db.add_all([admin, receptionist, technician])
            db.flush()

            patient = Patient(
                lab_id=1,
                patient_code="P-0001",
                full_name="Sample Test Patient",
                date_of_birth=date(1990, 6, 15),
                age_years=36,
                gender="Female",
                phone="9000000201",
                created_at=datetime.now(),
            )
            t_cbc = Test(
                lab_id=1,
                code="CBC",
                name="Complete Blood Count",
                department="HAEMATOLOGY",
                specimen_type="Whole Blood (EDTA)",
                price=350.0,
            )
            t_tsh = Test(
                lab_id=1,
                code="TSH",
                name="Thyroid Stimulating Hormone",
                department="ENDOCRINOLOGY",
                specimen_type="Serum",
                price=450.0,
            )
            t_hb = Test(
                lab_id=1,
                code="HB",
                name="Hemoglobin",
                department="HAEMATOLOGY",
                specimen_type="Whole Blood (EDTA)",
                price=150.0,
            )
            db.add_all([patient, t_cbc, t_tsh, t_hb])
            db.flush()

            visit = PatientVisit(
                lab_id=1,
                visit_code="VIS-0001",
                patient_id=patient.id,
                visit_date=datetime.now(),
                visit_type="Walk-in",
            )
            db.add(visit)
            db.flush()

            order = Order(
                lab_id=1,
                order_code="ORD-0001",
                report_code="LP-R-2026-000001",
                patient_id=patient.id,
                visit_id=visit.id,
                status="booked",
                total_amount=950.0,
            )
            db.add(order)
            db.flush()

            db.add_all(
                [
                    OrderItem(
                        lab_id=1,
                        order_id=order.id,
                        test_id=t_cbc.id,
                        test_code_snapshot="CBC",
                        test_name_snapshot="Complete Blood Count",
                        department_snapshot="HAEMATOLOGY",
                        price_snapshot=350.0,
                    ),
                    OrderItem(
                        lab_id=1,
                        order_id=order.id,
                        test_id=t_hb.id,
                        test_code_snapshot="HB",
                        test_name_snapshot="Hemoglobin",
                        department_snapshot="HAEMATOLOGY",
                        price_snapshot=150.0,
                    ),
                    OrderItem(
                        lab_id=1,
                        order_id=order.id,
                        test_id=t_tsh.id,
                        test_code_snapshot="TSH",
                        test_name_snapshot="Thyroid Stimulating Hormone",
                        department_snapshot="ENDOCRINOLOGY",
                        price_snapshot=450.0,
                    ),
                ]
            )
            db.commit()

            self.order_id = order.id
            self.admin_headers = {
                "Authorization": f"Bearer {create_access_token(admin)}"
            }
            self.desk_headers = {
                "Authorization": f"Bearer {create_access_token(receptionist)}"
            }
            self.tech_headers = {
                "Authorization": f"Bearer {create_access_token(technician)}"
            }

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_requires_auth(self) -> None:
        res = self.client.get("/api/samples")
        self.assertEqual(res.status_code, 401)

    def test_generate_groups_by_specimen_and_lifecycle_transitions(self) -> None:
        # Pending order shows up before generation
        pending = self.client.get(
            "/api/samples/pending-orders", headers=self.desk_headers
        )
        self.assertEqual(pending.status_code, 200)
        self.assertEqual(len(pending.json()), 1)

        # Generate groups CBC + HB into one EDTA tube, TSH into one Serum tube
        gen = self.client.post(
            f"/api/samples/generate-for-order/{self.order_id}",
            headers=self.desk_headers,
        )
        self.assertEqual(gen.status_code, 200)
        payload = gen.json()
        self.assertEqual(payload["created_count"], 2)
        by_specimen = {s["specimen_type"]: s for s in payload["samples"]}
        self.assertEqual(len(by_specimen["Whole Blood (EDTA)"]["linked_tests"]), 2)
        self.assertEqual(
            by_specimen["Whole Blood (EDTA)"]["container_type"], "EDTA Tube (Purple)"
        )
        self.assertEqual(len(by_specimen["Serum"]["linked_tests"]), 1)
        self.assertTrue(
            by_specimen["Serum"]["sample_code"].startswith("LP-S-")
        )

        edta_id = by_specimen["Whole Blood (EDTA)"]["id"]
        serum_id = by_specimen["Serum"]["id"]

        # Invalid jump (pending_collection -> in_processing) fails
        bad = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "in_processing"},
            headers=self.tech_headers,
        )
        self.assertEqual(bad.status_code, 400)

        # Receptionist collects & receives
        r1 = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "collected", "volume_ml": 3.0},
            headers=self.desk_headers,
        )
        self.assertEqual(r1.status_code, 200)
        self.assertIsNotNone(r1.json()["collected_at"])

        r2 = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "received", "storage_location": "Rack A-1"},
            headers=self.desk_headers,
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["storage_location"], "Rack A-1")

        # Receptionist cannot mark sample in_processing
        forbidden = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "in_processing"},
            headers=self.desk_headers,
        )
        self.assertEqual(forbidden.status_code, 403)

        # Tech processes and completes
        r3 = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "in_processing"},
            headers=self.tech_headers,
        )
        self.assertEqual(r3.status_code, 200)
        r4 = self.client.patch(
            f"/api/samples/{edta_id}/status",
            json={"status": "completed"},
            headers=self.tech_headers,
        )
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(len(r4.json()["events"]), 5)

        # Rejection requires a reason
        rej_no_reason = self.client.patch(
            f"/api/samples/{serum_id}/status",
            json={"status": "rejected"},
            headers=self.tech_headers,
        )
        self.assertEqual(rej_no_reason.status_code, 422)

        rej = self.client.patch(
            f"/api/samples/{serum_id}/status",
            json={"status": "rejected", "rejection_reason": "Hemolyzed specimen"},
            headers=self.tech_headers,
        )
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.json()["rejection_reason"], "Hemolyzed specimen")

        # Recollection spawns linked urgent tube
        recol = self.client.post(
            f"/api/samples/{serum_id}/recollect",
            json={"notes": "Fresh draw requested"},
            headers=self.desk_headers,
        )
        self.assertEqual(recol.status_code, 201)
        recol_data = recol.json()
        self.assertTrue(recol_data["is_recollection"])
        self.assertEqual(recol_data["parent_sample_id"], serum_id)
        self.assertEqual(recol_data["priority"], "urgent")
        self.assertEqual(len(recol_data["linked_tests"]), 1)

    def test_delayed_sample_detection(self) -> None:
        gen = self.client.post(
            f"/api/samples/generate-for-order/{self.order_id}",
            headers=self.admin_headers,
        )
        sample_id = gen.json()["samples"][0]["id"]

        # Backdate created_at by 6 hours to trigger routine delayed alert (>4h)
        with self.TestingSessionLocal() as db:
            sample = db.get(Sample, sample_id)
            assert sample is not None
            sample.created_at = datetime.now() - timedelta(hours=6)
            db.commit()

        res = self.client.get(
            "/api/samples?delayed_only=true", headers=self.admin_headers
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["total"], 1)
        self.assertTrue(data["items"][0]["is_delayed"])
        self.assertEqual(data["stats"]["delayed_count"], 1)


if __name__ == "__main__":
    unittest.main()
