"""Tests for patient registration, duplicate detection, search, edit, and visits."""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import LabSetting, StaffUser
from app.security import create_access_token, hash_password


class PatientApiTests(unittest.TestCase):
    """End-to-end API + SQLite database tests for Patient Registration."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_patients.db"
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
            tech = StaffUser(
                lab_id=1,
                staff_code="STF-0001",
                username="tech",
                full_name="Test Technician",
                role="technician",
                password_hash=hash_password("Tech@123"),
                is_active=True,
            )
            db.add(tech)
            db.commit()
            db.refresh(tech)
            self.headers = {"Authorization": f"Bearer {create_access_token(tech)}"}

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def test_register_search_duplicate_edit_and_revisit(self) -> None:
        create_res = self.client.post(
            "/api/patients",
            headers=self.headers,
            json={
                "full_name": "Kiran Deshpande",
                "age_years": 42,
                "gender": "Male",
                "phone": "+91 98765-43210",
                "address": "Pune, Maharashtra",
                "email": "kiran@example.com",
                "referring_doctor": "Dr. Joshi",
                "visit_type": "Walk-in",
                "visit_notes": "Fasting checkup",
            },
        )
        self.assertEqual(create_res.status_code, 201)
        created = create_res.json()
        self.assertEqual(created["patient_code"], "P-0001")
        self.assertEqual(created["phone"], "919876543210")
        self.assertEqual(created["visit_count"], 1)
        self.assertEqual(created["visits"][0]["visit_code"], "VIS-0001")

        dup_res = self.client.post(
            "/api/patients/check-duplicate",
            headers=self.headers,
            json={"full_name": "Kiran Deshpande", "phone": "919876543210"},
        )
        self.assertEqual(dup_res.status_code, 200)
        self.assertTrue(dup_res.json()["has_potential_duplicates"])

        blocked_res = self.client.post(
            "/api/patients",
            headers=self.headers,
            json={
                "full_name": "Kiran Deshpande",
                "age_years": 42,
                "gender": "Male",
                "phone": "919876543210",
            },
        )
        self.assertEqual(blocked_res.status_code, 409)

        visit_res = self.client.post(
            f"/api/patients/{created['id']}/visits",
            headers=self.headers,
            json={
                "visit_type": "Follow-up",
                "referring_doctor": "Dr. Kulkarni",
                "notes": "Follow-up blood test",
            },
        )
        self.assertEqual(visit_res.status_code, 201)
        self.assertEqual(visit_res.json()["visit_code"], "VIS-0002")

        patch_res = self.client.patch(
            f"/api/patients/{created['id']}",
            headers=self.headers,
            json={"address": "Kothrud, Pune", "age_years": 43},
        )
        self.assertEqual(patch_res.status_code, 200)
        updated = patch_res.json()
        self.assertEqual(updated["address"], "Kothrud, Pune")
        self.assertEqual(updated["display_age"], 43)
        self.assertEqual(updated["visit_count"], 2)

        search_res = self.client.get(
            "/api/patients", headers=self.headers, params={"q": "Kiran"}
        )
        self.assertEqual(search_res.status_code, 200)
        self.assertEqual(search_res.json()["total"], 1)
        self.assertEqual(search_res.json()["items"][0]["patient_code"], "P-0001")

    def test_validation_requires_age_or_dob(self) -> None:
        res = self.client.post(
            "/api/patients",
            headers=self.headers,
            json={
                "full_name": "Missing Age",
                "gender": "Female",
                "phone": "9876500000",
            },
        )
        self.assertEqual(res.status_code, 422)


if __name__ == "__main__":
    unittest.main()
