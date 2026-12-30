"""Stage 1 tests: Authentication, RBAC, Staff Management, Doctors, Settings & Audit Logs."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import LabSetting, StaffUser
from app.security import hash_password


class Stage1AuthRbacTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_stage1.db"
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
            db.add_all(
                [
                    StaffUser(
                        lab_id=1,
                        staff_code="STF-0001",
                        username="admin",
                        full_name="Admin User",
                        role="administrator",
                        password_hash=hash_password("Admin@123"),
                        is_active=True,
                    ),
                    StaffUser(
                        lab_id=1,
                        staff_code="STF-0002",
                        username="tech",
                        full_name="Tech User",
                        role="technician",
                        password_hash=hash_password("Tech@123"),
                        is_active=True,
                    ),
                ]
            )
            db.commit()

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _login(self, username: str, password: str) -> dict[str, str]:
        res = self.client.post(
            "/api/auth/login", json={"username": username, "password": password}
        )
        self.assertEqual(res.status_code, 200, res.text)
        token = res.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_login_and_rbac_enforcement(self) -> None:
        # Unauthenticated requests fail with 401
        self.assertEqual(self.client.get("/api/patients").status_code, 401)
        self.assertEqual(self.client.get("/api/staff").status_code, 401)

        # Public branding endpoint is accessible for login UI
        pub = self.client.get("/api/settings/public")
        self.assertEqual(pub.status_code, 200)
        self.assertEqual(pub.json()["lab_name"], "LabPulse QA")

        # Technician cannot manage staff or update lab settings (403)
        tech_headers = self._login("tech", "Tech@123")
        self.assertEqual(self.client.get("/api/staff", headers=tech_headers).status_code, 403)
        self.assertEqual(
            self.client.patch(
                "/api/settings", headers=tech_headers, json={"lab_name": "Hijacked"}
            ).status_code,
            403,
        )

        # Administrator can create staff, reset password, update settings, and read audit logs
        admin_headers = self._login("admin", "Admin@123")
        create_staff = self.client.post(
            "/api/staff",
            headers=admin_headers,
            json={
                "username": "approver1",
                "full_name": "Dr. Meera Patwardhan",
                "role": "approver",
                "designation": "Pathologist",
                "qualification": "MD",
                "password": "Approve@123",
            },
        )
        self.assertEqual(create_staff.status_code, 201)
        self.assertEqual(create_staff.json()["staff_code"], "STF-0003")

        # New staff user can log in immediately
        approver_headers = self._login("approver1", "Approve@123")
        me = self.client.get("/api/auth/me", headers=approver_headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["role"], "approver")

        # Approver cannot register patients (403)
        reg_attempt = self.client.post(
            "/api/patients",
            headers=approver_headers,
            json={
                "full_name": "Blocked Patient",
                "age_years": 30,
                "gender": "Male",
                "phone": "9888877777",
            },
        )
        self.assertEqual(reg_attempt.status_code, 403)

        # Doctor creation & duplicate protection
        doc_res = self.client.post(
            "/api/doctors",
            headers=tech_headers,
            json={"full_name": "Dr. R. Deshmukh", "specialization": "Cardiology"},
        )
        self.assertEqual(doc_res.status_code, 201)
        self.assertEqual(doc_res.json()["doctor_code"], "DOC-0001")
        dup_doc = self.client.post(
            "/api/doctors",
            headers=tech_headers,
            json={"full_name": "Dr. R. Deshmukh"},
        )
        self.assertEqual(dup_doc.status_code, 409)

        # Lab branding update & audit logs
        upd_settings = self.client.patch(
            "/api/settings",
            headers=admin_headers,
            json={
                "lab_name": "LabPulse Central Diagnostics",
                "default_signatory_name": "Dr. Meera Patwardhan",
                "show_patient_phone_on_report": False,
            },
        )
        self.assertEqual(upd_settings.status_code, 200)
        self.assertEqual(upd_settings.json()["lab_name"], "LabPulse Central Diagnostics")
        self.assertFalse(upd_settings.json()["show_patient_phone_on_report"])

        logs = self.client.get("/api/settings/audit-logs", headers=admin_headers)
        self.assertEqual(logs.status_code, 200)
        actions = [item["action"] for item in logs.json()]
        self.assertIn("staff.create", actions)
        self.assertIn("doctor.create", actions)
        self.assertIn("settings.update", actions)


if __name__ == "__main__":
    unittest.main()
