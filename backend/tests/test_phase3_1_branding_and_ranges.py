"""Phase 3.1 tests: Configurable branding, variable Lab Director, reference ranges & immutability."""

import json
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
from app.models import GeneratedReport, LabSetting, StaffUser, Test, TestParameter
from app.security import create_access_token, hash_password


class Phase31BrandingAndRangesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_phase3_1.db"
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
            # Start with completely blank laboratory branding!
            db.add(LabSetting(id=1, lab_code="LAB-0001", lab_name=""))
            admin = StaffUser(
                lab_id=1,
                staff_code="STF-0001",
                username="admin",
                full_name="System Admin",
                role="administrator",
                password_hash=hash_password("Admin@123"),
                is_active=True,
            )
            approver = StaffUser(
                lab_id=1,
                staff_code="STF-0002",
                username="approver",
                full_name="Pathology Approver",
                role="approver",
                password_hash=hash_password("Approve@123"),
                is_active=True,
            )
            db.add_all([admin, approver])
            db.commit()
            ensure_test_catalogue(db, lab_id=1)

            cbc = db.scalar(select(Test).where(Test.code == "CBC"))
            assert cbc is not None
            self.cbc_id = cbc.id
            hb_param = db.scalar(
                select(TestParameter).where(
                    TestParameter.test_id == cbc.id, TestParameter.parameter_code == "HB"
                )
            )
            assert hb_param is not None
            self.hb_param_id = hb_param.id

            self.admin_headers = {"Authorization": f"Bearer {create_access_token(admin)}"}
            self.approver_headers = {
                "Authorization": f"Bearer {create_access_token(approver)}"
            }

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _register_patient_cbc(self, name: str, gender: str, dob: str, phone: str) -> int:
        res = self.client.post(
            "/api/patients",
            json={
                "full_name": name,
                "date_of_birth": dob,
                "gender": gender,
                "phone": phone,
                "test_ids": [self.cbc_id],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(res.status_code, 201)
        return res.json()["orders"][0]["id"]

    def _complete_cbc_values(self, sheet: dict, hb_value: float) -> list[dict]:
        vals = []
        for p in sheet["parameters"]:
            vals.append(
                {
                    "order_item_id": p["order_item_id"],
                    "test_id": p["test_id"],
                    "parameter_id": p["parameter_id"],
                    "parameter_code": p["parameter_code"],
                    "value_numeric": hb_value if p["parameter_code"] == "HB" else 5.0,
                }
            )
        return vals

    def test_blank_branding_preview_and_updates_preserve_old_approved_reports(self) -> None:
        # 1. Preview PDF with blank laboratory branding succeeds cleanly
        preview1 = self.client.get(
            "/api/settings/preview-report", headers=self.admin_headers
        )
        self.assertEqual(preview1.status_code, 200)
        self.assertTrue(preview1.content.startswith(b"%PDF-"))
        # Confirm hardcoded legacy name/address are NOT present in raw settings
        s0 = self.client.get("/api/settings", headers=self.admin_headers).json()
        self.assertEqual(s0["lab_name"], "")
        self.assertIsNone(s0["address"])
        self.assertIsNone(s0["default_signatory_name"])

        # 2. Configure branding + variable Lab Director #1
        upd1 = self.client.patch(
            "/api/settings",
            json={
                "lab_name": "Alpha Pathology Lab",
                "address": "42 Station Road",
                "city": "Nagpur",
                "state": "Maharashtra",
                "pin_code": "440001",
                "phone": "9800001111",
                "default_signatory_name": "Dr. Kavita Rao",
                "default_signatory_qualification": "MD (Pathology)",
                "default_signatory_designation": "Lab Director",
            },
            headers=self.admin_headers,
        )
        self.assertEqual(upd1.status_code, 200)

        # Configure age/sex-specific reference intervals for HB
        # Adult Male: 13.0 - 17.0
        self.assertEqual(
            self.client.post(
                f"/api/tests/parameters/{self.hb_param_id}/intervals",
                json={
                    "gender": "Male",
                    "age_min_years": 18,
                    "age_max_years": 100,
                    "sample_type": "EDTA Whole Blood",
                    "effective_date": date.today().isoformat(),
                    "lower_limit": 13.0,
                    "upper_limit": 17.0,
                },
                headers=self.admin_headers,
            ).status_code,
            201,
        )
        # Adult Female: 12.0 - 15.5
        self.assertEqual(
            self.client.post(
                f"/api/tests/parameters/{self.hb_param_id}/intervals",
                json={
                    "gender": "Female",
                    "age_min_years": 18,
                    "age_max_years": 100,
                    "lower_limit": 12.0,
                    "upper_limit": 15.5,
                },
                headers=self.admin_headers,
            ).status_code,
            201,
        )

        # Order 1: Adult Male, HB=12.5 -> LOW (missing TLC interval MUST stay None, NOT normal!)
        o1 = self._register_patient_cbc("Male Adult", "Male", "1990-01-01", "9100000001")
        sheet1 = self.client.get(f"/api/results/orders/{o1}", headers=self.admin_headers).json()

        # Cannot approve incomplete report
        self.assertEqual(
            self.client.post(
                f"/api/results/orders/{o1}/approve",
                json={},
                headers=self.approver_headers,
            ).status_code,
            400,
        )

        save1 = self.client.put(
            f"/api/results/orders/{o1}",
            json={
                "action": "submit_for_approval",
                "values": self._complete_cbc_values(sheet1, hb_value=12.5),
            },
            headers=self.admin_headers,
        )
        self.assertEqual(save1.status_code, 200)
        hb1 = next(p for p in save1.json()["parameters"] if p["parameter_code"] == "HB")
        tlc1 = next(p for p in save1.json()["parameters"] if p["parameter_code"] == "TLC")
        self.assertEqual(hb1["flag"], "low")
        self.assertIsNone(tlc1["flag"])  # Missing interval must NOT be falsely normal!

        self.assertEqual(
            self.client.post(
                f"/api/results/orders/{o1}/approve",
                json={},
                headers=self.approver_headers,
            ).status_code,
            200,
        )

        # 3 & 4. Change Lab Name & Lab Director #2
        self.assertEqual(
            self.client.patch(
                "/api/settings",
                json={
                    "lab_name": "Beta Diagnostics Center",
                    "default_signatory_name": "Dr. Vikram Deshmukh",
                },
                headers=self.admin_headers,
            ).status_code,
            200,
        )

        # Order 2: Adult Female, HB=14.0 -> Normal under Female 12.0-15.5 (and HB=16.5 -> High!)
        o2 = self._register_patient_cbc("Female Adult", "Female", "1992-01-01", "9100000002")
        sheet2 = self.client.get(f"/api/results/orders/{o2}", headers=self.admin_headers).json()
        save2 = self.client.put(
            f"/api/results/orders/{o2}",
            json={
                "action": "submit_for_approval",
                "values": self._complete_cbc_values(sheet2, hb_value=16.5),
            },
            headers=self.admin_headers,
        )
        hb2 = next(p for p in save2.json()["parameters"] if p["parameter_code"] == "HB")
        self.assertEqual(hb2["reference_text"], "12 - 15.5")
        self.assertEqual(hb2["flag"], "high")

        self.assertEqual(
            self.client.post(
                f"/api/results/orders/{o2}/approve",
                json={},
                headers=self.approver_headers,
            ).status_code,
            200,
        )

        # 10. Verify Order 1's preserved snapshot still has Alpha Pathology Lab & Dr. Kavita Rao
        with self.TestingSessionLocal() as db:
            rep1 = db.scalar(select(GeneratedReport).where(GeneratedReport.order_id == o1))
            rep2 = db.scalar(select(GeneratedReport).where(GeneratedReport.order_id == o2))
            assert rep1 is not None and rep2 is not None
            snap1 = json.loads(rep1.snapshot_json)
            snap2 = json.loads(rep2.snapshot_json)

            self.assertEqual(snap1["lab"]["lab_name"], "Alpha Pathology Lab")
            self.assertEqual(snap1["approved_by_name"], "Dr. Kavita Rao")

            self.assertEqual(snap2["lab"]["lab_name"], "Beta Diagnostics Center")
            self.assertEqual(snap2["approved_by_name"], "Dr. Vikram Deshmukh")

        # Audit logs recorded branding changes
        logs = self.client.get("/api/settings/audit-logs", headers=self.admin_headers).json()
        self.assertTrue(any(l["action"] == "settings.update" for l in logs))


if __name__ == "__main__":
    unittest.main()
