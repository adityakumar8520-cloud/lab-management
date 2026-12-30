"""Tests for Doctor dropdown, Test Catalogue + Intervals, Multi-Test Registration, Orders & Billing."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.catalogue_seed import ensure_test_catalogue
from app.database import Base, get_db
from app.main import app
from app.models import LabSetting, StaffUser
from app.security import create_access_token, hash_password


class RegistrationOrdersCatalogueTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_reg_orders.db"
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
            db.add(LabSetting(id=1, lab_code="LAB-0001", lab_name="LabPulse QA"))
            admin = StaffUser(
                lab_id=1,
                staff_code="STF-0001",
                username="admin",
                full_name="Admin User",
                role="administrator",
                password_hash=hash_password("Admin@123"),
                is_active=True,
            )
            tech = StaffUser(
                lab_id=1,
                staff_code="STF-0002",
                username="tech",
                full_name="Tech User",
                role="technician",
                password_hash=hash_password("Tech@123"),
                is_active=True,
            )
            approver = StaffUser(
                lab_id=1,
                staff_code="STF-0003",
                username="approver",
                full_name="Pathologist",
                role="approver",
                password_hash=hash_password("Approve@123"),
                is_active=True,
            )
            db.add_all([admin, tech, approver])
            db.commit()
            db.refresh(admin)
            db.refresh(tech)
            db.refresh(approver)
            ensure_test_catalogue(db, lab_id=1)
            self.admin_headers = {"Authorization": f"Bearer {create_access_token(admin)}"}
            self.tech_headers = {"Authorization": f"Bearer {create_access_token(tech)}"}
            self.approver_headers = {"Authorization": f"Bearer {create_access_token(approver)}"}

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_doctor_dropdown_multi_test_registration_approval_and_payment(self) -> None:
        # 1. Create a doctor directly (as from "+ Add New Doctor" modal)
        doc_res = self.client.post(
            "/api/doctors",
            headers=self.tech_headers,
            json={
                "full_name": "Dr. Kavita Kulkarni",
                "specialization": "Internal Medicine",
                "clinic_name": "City Care Clinic",
                "phone": "9822011223",
                "address": "FC Road, Pune",
            },
        )
        self.assertEqual(doc_res.status_code, 201)
        doc = doc_res.json()
        self.assertEqual(doc["address"], "FC Road, Pune")

        # 2. Search doctors by specialization
        search_docs = self.client.get(
            "/api/doctors",
            headers=self.tech_headers,
            params={"q": "Internal", "active_only": "true"},
        )
        self.assertEqual(search_docs.status_code, 200)
        self.assertEqual(len(search_docs.json()), 1)

        # 3. Verify department test catalogue & configure a parameter reference interval
        tests_res = self.client.get(
            "/api/tests", headers=self.tech_headers, params={"active_only": "true"}
        )
        self.assertEqual(tests_res.status_code, 200)
        tests = tests_res.json()
        cbc = next(t for t in tests if t["code"] == "CBC")
        widal = next(t for t in tests if t["code"] == "WIDAL")
        tsh = next(t for t in tests if t["code"] == "TSH")

        cbc_detail = self.client.get(f"/api/tests/{cbc['id']}", headers=self.admin_headers).json()
        self.assertGreaterEqual(len(cbc_detail["parameters"]), 19)
        hb_param = cbc_detail["parameters"][0]
        interval_res = self.client.post(
            f"/api/tests/parameters/{hb_param['id']}/intervals",
            headers=self.admin_headers,
            json={"gender": "Female", "lower_limit": 12.0, "upper_limit": 15.0},
        )
        self.assertEqual(interval_res.status_code, 201)

        # 4. Register patient with doctor_id and multiple tests (including an intentional duplicate ID)
        reg_res = self.client.post(
            "/api/patients",
            headers=self.tech_headers,
            json={
                "full_name": "Sunita Joshi",
                "age_years": 35,
                "gender": "Female",
                "phone": "9811122233",
                "doctor_id": doc["id"],
                "visit_type": "Doctor Referral",
                "test_ids": [cbc["id"], widal["id"], cbc["id"]],
            },
        )
        self.assertEqual(reg_res.status_code, 201, reg_res.text)
        patient = reg_res.json()
        self.assertEqual(patient["doctor_id"], doc["id"])
        self.assertEqual(patient["visits"][0]["doctor_id"], doc["id"])
        self.assertEqual(len(patient["orders"]), 1)
        order = patient["orders"][0]
        self.assertTrue(order["report_code"].startswith("LP-R-"))
        # Duplicate CBC ID must be deduplicated -> only CBC + WIDAL
        self.assertEqual(len(order["test_names"]), 2)
        expected_total = cbc["price"] + widal["price"]
        self.assertAlmostEqual(order["total_amount"], expected_total)

        # 5. Walk-in / Self-referred returning visit with TSH
        walkin_res = self.client.post(
            f"/api/patients/{patient['id']}/visits",
            headers=self.tech_headers,
            json={
                "doctor_id": None,
                "visit_type": "Walk-in",
                "test_ids": [tsh["id"]],
            },
        )
        self.assertEqual(walkin_res.status_code, 201)
        self.assertTrue(walkin_res.json()["report_code"].startswith("LP-R-"))

        # 6. Deactivate doctor -> hidden from active_only, blocked for new visits, preserved in historical orders
        deact = self.client.patch(
            f"/api/doctors/{doc['id']}",
            headers=self.admin_headers,
            json={"is_active": False},
        )
        self.assertEqual(deact.status_code, 200)
        active_docs = self.client.get(
            "/api/doctors", headers=self.tech_headers, params={"active_only": "true"}
        ).json()
        self.assertEqual(len(active_docs), 0)

        blocked_visit = self.client.post(
            f"/api/patients/{patient['id']}/visits",
            headers=self.tech_headers,
            json={"doctor_id": doc["id"], "visit_type": "Follow-up"},
        )
        self.assertEqual(blocked_visit.status_code, 400)

        orders_list = self.client.get("/api/orders", headers=self.tech_headers).json()
        self.assertEqual(orders_list["total"], 2)
        first_order = next(o for o in orders_list["items"] if o["id"] == order["id"])
        self.assertEqual(first_order["referring_doctor"], "Dr. Kavita Kulkarni")

        # 7. Order workflow: technician marks reviewed, technician cannot approve (403), approver approves
        rev = self.client.patch(
            f"/api/orders/{order['id']}/status",
            headers=self.tech_headers,
            json={"status": "reviewed"},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["status"], "reviewed")

        awaiting_approval = self.client.get(
            "/api/orders", headers=self.approver_headers, params={"status": "reviewed"}
        ).json()
        self.assertEqual(awaiting_approval["total"], 1)

        tech_approve = self.client.patch(
            f"/api/orders/{order['id']}/status",
            headers=self.tech_headers,
            json={"status": "approved"},
        )
        self.assertEqual(tech_approve.status_code, 403)

        app_res = self.client.patch(
            f"/api/orders/{order['id']}/status",
            headers=self.approver_headers,
            json={"status": "approved"},
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertEqual(app_res.json()["status"], "approved")

        # 8. Payment updates real dashboard revenue & pending payments
        pay_res = self.client.post(
            f"/api/orders/{order['id']}/payments",
            headers=self.admin_headers,
            json={"amount": expected_total, "payment_method": "UPI"},
        )
        self.assertEqual(pay_res.status_code, 200)
        self.assertEqual(pay_res.json()["payment_status"], "paid")

        dash = self.client.get("/api/dashboard/overview", headers=self.admin_headers).json()
        self.assertAlmostEqual(dash["stats"]["todays_revenue"], expected_total)
        self.assertAlmostEqual(dash["stats"]["pending_payments"], tsh["price"])


if __name__ == "__main__":
    unittest.main()
