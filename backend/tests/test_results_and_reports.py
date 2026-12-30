"""Phase 3 end-to-end tests: Result Entry, Flagging, Approval & PDF Report Generation."""

import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.catalogue_seed import ensure_test_catalogue
from app.database import Base, get_db
from app.main import app
from app.models import (
    Doctor,
    LabSetting,
    ReferenceInterval,
    StaffUser,
    Test,
    TestParameter,
)
from app.security import create_access_token, hash_password


class ResultsAndPdfReportTests(unittest.TestCase):
    """Test complete workflow from registration through immutable PDF report generation."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_phase3.db"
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
            db.add(
                LabSetting(
                    id=1,
                    lab_code="LAB-0001",
                    lab_name="LabPulse Diagnostic Center",
                    tagline="Accurate Reports, Reliable Diagnostics",
                    address="123 Medical Plaza",
                )
            )
            admin = StaffUser(
                lab_id=1,
                staff_code="STF-0001",
                username="admin",
                full_name="Test Admin",
                role="administrator",
                password_hash=hash_password("Admin@123"),
                is_active=True,
            )
            desk = StaffUser(
                lab_id=1,
                staff_code="STF-0002",
                username="desk",
                full_name="Front Desk",
                role="receptionist",
                password_hash=hash_password("Desk@123"),
                is_active=True,
            )
            tech = StaffUser(
                lab_id=1,
                staff_code="STF-0003",
                username="tech",
                full_name="Rajesh Tech",
                role="technician",
                password_hash=hash_password("Tech@123"),
                is_active=True,
            )
            approver = StaffUser(
                lab_id=1,
                staff_code="STF-0004",
                username="approver",
                full_name="Dr. Sameer Joshi",
                role="approver",
                designation="Consultant Pathologist (MD)",
                password_hash=hash_password("Approve@123"),
                is_active=True,
            )
            doc = Doctor(
                lab_id=1,
                doctor_code="DOC-0001",
                full_name="Dr. R. Kulkarni",
                specialization="Internal Medicine",
                is_active=True,
            )
            db.add_all([admin, desk, tech, approver, doc])
            db.commit()

            ensure_test_catalogue(db, lab_id=1)

            # Configure a lab-verified reference interval for HB (Male) and TLC (Any)
            cbc = db.scalar(select(Test).where(Test.code == "CBC"))
            widal = db.scalar(select(Test).where(Test.code == "WIDAL"))
            assert cbc is not None and widal is not None
            self.cbc_id = cbc.id
            self.widal_id = widal.id
            self.doc_id = doc.id

            hb_param = db.scalar(
                select(TestParameter).where(
                    TestParameter.test_id == cbc.id, TestParameter.parameter_code == "HB"
                )
            )
            assert hb_param is not None
            db.add(
                ReferenceInterval(
                    lab_id=1,
                    parameter_id=hb_param.id,
                    gender="Male",
                    age_min_years=18,
                    age_max_years=100,
                    lower_limit=13.0,
                    upper_limit=17.0,
                    critical_low=7.0,
                    critical_high=20.0,
                )
            )
            db.commit()

            self.admin_headers = {"Authorization": f"Bearer {create_access_token(admin)}"}
            self.desk_headers = {"Authorization": f"Bearer {create_access_token(desk)}"}
            self.tech_headers = {"Authorization": f"Bearer {create_access_token(tech)}"}
            self.approver_headers = {
                "Authorization": f"Bearer {create_access_token(approver)}"
            }

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_full_end_to_end_workflow_and_pdf_generation(self) -> None:
        # 1. Patient Registration + Test Selection (CBC + Widal)
        reg = self.client.post(
            "/api/patients",
            json={
                "full_name": "Arjun Mehta",
                "date_of_birth": date(1990, 5, 10).isoformat(),
                "gender": "Male",
                "phone": "9876543210",
                "doctor_id": self.doc_id,
                "test_ids": [self.cbc_id, self.widal_id],
            },
            headers=self.desk_headers,
        )
        self.assertEqual(reg.status_code, 201)
        patient = reg.json()
        order_id = patient["orders"][0]["id"]

        # 2. Sample Generation, Collection & Processing
        gen = self.client.post(
            f"/api/samples/generate-for-order/{order_id}",
            headers=self.desk_headers,
        )
        self.assertEqual(gen.status_code, 200)
        samples = gen.json()["samples"]
        self.assertEqual(len(samples), 2)
        for s in samples:
            self.assertEqual(
                self.client.patch(
                    f"/api/samples/{s['id']}/status",
                    json={"status": "collected"},
                    headers=self.desk_headers,
                ).status_code,
                200,
            )
            self.assertEqual(
                self.client.patch(
                    f"/api/samples/{s['id']}/status",
                    json={"status": "received"},
                    headers=self.desk_headers,
                ).status_code,
                200,
            )
            self.assertEqual(
                self.client.patch(
                    f"/api/samples/{s['id']}/status",
                    json={"status": "in_processing"},
                    headers=self.tech_headers,
                ).status_code,
                200,
            )

        # 3. Fetch dynamic Result Sheet (CBC has 19 params + Widal 4 = 23)
        sheet_res = self.client.get(
            f"/api/results/orders/{order_id}", headers=self.tech_headers
        )
        self.assertEqual(sheet_res.status_code, 200)
        sheet = sheet_res.json()
        self.assertEqual(len(sheet["parameters"]), 23)

        hb_row = next(p for p in sheet["parameters"] if p["parameter_code"] == "HB")
        self.assertTrue(hb_row["has_verified_interval"])
        self.assertEqual(hb_row["reference_text"], "13 - 17")

        # 4. Incomplete submit must fail (422)
        incomplete = self.client.put(
            f"/api/results/orders/{order_id}",
            json={
                "action": "submit_for_approval",
                "values": [
                    {
                        "order_item_id": hb_row["order_item_id"],
                        "test_id": hb_row["test_id"],
                        "parameter_id": hb_row["parameter_id"],
                        "parameter_code": "HB",
                        "value_numeric": 11.2,
                    }
                ],
            },
            headers=self.tech_headers,
        )
        self.assertEqual(incomplete.status_code, 422)

        # 5. Draft save succeeds & calculates LOW flag for HB=11.2
        draft = self.client.put(
            f"/api/results/orders/{order_id}",
            json={
                "action": "draft",
                "values": [
                    {
                        "order_item_id": hb_row["order_item_id"],
                        "test_id": hb_row["test_id"],
                        "parameter_id": hb_row["parameter_id"],
                        "parameter_code": "HB",
                        "value_numeric": 11.2,
                    }
                ],
            },
            headers=self.tech_headers,
        )
        self.assertEqual(draft.status_code, 200)
        self.assertEqual(draft.json()["order_status"], "draft")
        saved_hb = next(
            p for p in draft.json()["parameters"] if p["parameter_code"] == "HB"
        )
        self.assertEqual(saved_hb["flag"], "low")

        # 6. Complete all 23 parameters and submit for approval
        full_values = []
        for p in sheet["parameters"]:
            if p["parameter_code"] == "HB":
                full_values.append(
                    {
                        "order_item_id": p["order_item_id"],
                        "test_id": p["test_id"],
                        "parameter_id": p["parameter_id"],
                        "parameter_code": p["parameter_code"],
                        "value_numeric": 11.2,
                    }
                )
            elif p["result_type"] == "numerical":
                full_values.append(
                    {
                        "order_item_id": p["order_item_id"],
                        "test_id": p["test_id"],
                        "parameter_id": p["parameter_id"],
                        "parameter_code": p["parameter_code"],
                        "value_numeric": 10.0,
                    }
                )
            else:
                full_values.append(
                    {
                        "order_item_id": p["order_item_id"],
                        "test_id": p["test_id"],
                        "parameter_id": p["parameter_id"],
                        "parameter_code": p["parameter_code"],
                        "value_text": "Negative",
                    }
                )

        submit = self.client.put(
            f"/api/results/orders/{order_id}",
            json={"action": "submit_for_approval", "values": full_values},
            headers=self.tech_headers,
        )
        self.assertEqual(submit.status_code, 200)
        self.assertEqual(submit.json()["order_status"], "reviewed")
        self.assertGreaterEqual(len(submit.json()["audit_history"]), 23)

        # Dashboard shows 1 report awaiting approval
        ov1 = self.client.get("/api/dashboard/overview", headers=self.approver_headers)
        self.assertEqual(ov1.json()["stats"]["reports_awaiting_approval"], 1)

        # 7. Technician cannot approve (403)
        tech_approve = self.client.post(
            f"/api/results/orders/{order_id}/approve",
            json={},
            headers=self.tech_headers,
        )
        self.assertEqual(tech_approve.status_code, 403)

        # 8. Authorized Pathologist approves & generates immutable report snapshot
        approved = self.client.post(
            f"/api/results/orders/{order_id}/approve",
            json={"notes": "Verified and released"},
            headers=self.approver_headers,
        )
        self.assertEqual(approved.status_code, 200)
        approved_data = approved.json()
        self.assertEqual(approved_data["order_status"], "report_generated")
        self.assertEqual(len(approved_data["generated_reports"]), 1)

        # Dashboard now shows 1 completed report & 0 awaiting approval
        ov2 = self.client.get("/api/dashboard/overview", headers=self.approver_headers)
        self.assertEqual(ov2.json()["stats"]["completed_reports"], 1)
        self.assertEqual(ov2.json()["stats"]["reports_awaiting_approval"], 0)

        # 9. Download PDF and confirm valid PDF binary
        pdf_res = self.client.get(
            f"/api/results/orders/{order_id}/pdf", headers=self.desk_headers
        )
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res.headers["content-type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_res.content), 2000)


if __name__ == "__main__":
    unittest.main()
