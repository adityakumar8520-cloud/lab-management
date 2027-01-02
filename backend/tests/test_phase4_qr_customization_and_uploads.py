"""Phase 4 tests: Report customization, unique per-patient QR online viewer & image upload/verify."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.catalogue_seed import ensure_test_catalogue
from app.database import Base, get_db
from app.main import app
from app.models import LabSetting, StaffUser, Test
from app.security import create_access_token, hash_password


def _make_tiny_png() -> bytes:
    img = Image.new("RGB", (64, 64), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class Phase4Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test_phase4.db"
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
            db.add(LabSetting(id=1, lab_code="LAB-0001", lab_name=""))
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
                full_name="Lab Tech",
                role="technician",
                password_hash=hash_password("Tech@123"),
                is_active=True,
            )
            db.add_all([admin, tech])
            db.commit()
            ensure_test_catalogue(db, lab_id=1)

            hb = db.scalar(select(Test).where(Test.code == "HB"))
            assert hb is not None
            self.hb_test_id = hb.id

            self.admin_headers = {"Authorization": f"Bearer {create_access_token(admin)}"}
            self.tech_headers = {"Authorization": f"Bearer {create_access_token(tech)}"}

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _create_approved_hb_order(self, name: str, phone: str, hb_val: float) -> dict:
        reg = self.client.post(
            "/api/patients",
            json={
                "full_name": name,
                "date_of_birth": "1992-05-10",
                "gender": "Male",
                "phone": phone,
                "test_ids": [self.hb_test_id],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(reg.status_code, 201)
        order_id = reg.json()["orders"][0]["id"]

        sheet = self.client.get(
            f"/api/results/orders/{order_id}", headers=self.admin_headers
        ).json()
        values = [
            {
                "order_item_id": p["order_item_id"],
                "test_id": p["test_id"],
                "parameter_id": p["parameter_id"],
                "parameter_code": p["parameter_code"],
                "value_numeric": hb_val,
            }
            for p in sheet["parameters"]
        ]
        save = self.client.put(
            f"/api/results/orders/{order_id}",
            json={"action": "submit_for_approval", "values": values},
            headers=self.admin_headers,
        )
        self.assertEqual(save.status_code, 200)

        appr = self.client.post(
            f"/api/results/orders/{order_id}/approve",
            json={},
            headers=self.admin_headers,
        )
        self.assertEqual(appr.status_code, 200)
        return appr.json()

    def test_customization_settings_and_preview_styles(self) -> None:
        # Reject invalid accent color & header style
        bad_color = self.client.patch(
            "/api/settings",
            json={"report_accent_color": "red"},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_color.status_code, 422)

        bad_style = self.client.patch(
            "/api/settings",
            json={"report_header_style": "unknown"},
            headers=self.admin_headers,
        )
        self.assertEqual(bad_style.status_code, 422)

        for style in ("classic", "centered", "minimal", "preprinted"):
            upd = self.client.patch(
                "/api/settings",
                json={
                    "report_accent_color": "#1d4ed8",
                    "report_header_style": style,
                    "letterhead_top_margin_mm": 22.0,
                    "show_qr_code_on_report": True,
                    "show_specimen_on_report": False,
                    "public_base_url": "https://reports.example.lab",
                },
                headers=self.admin_headers,
            )
            self.assertEqual(upd.status_code, 200)
            body = upd.json()
            self.assertEqual(body["report_header_style"], style)
            self.assertEqual(body["report_accent_color"], "#1d4ed8")

            preview = self.client.get(
                "/api/settings/preview-report", headers=self.admin_headers
            )
            self.assertEqual(preview.status_code, 200)
            self.assertTrue(preview.content.startswith(b"%PDF-"))

    def test_unique_qr_tokens_and_public_report_viewer(self) -> None:
        self.client.patch(
            "/api/settings",
            json={
                "show_patient_phone_on_report": False,
                "public_base_url": "https://reports.example.lab",
            },
            headers=self.admin_headers,
        )

        s1 = self._create_approved_hb_order("Patient One", "9111111111", 14.2)
        s2 = self._create_approved_hb_order("Patient Two", "9222222222", 12.8)

        tok1 = s1["generated_reports"][0]["share_token"]
        tok2 = s2["generated_reports"][0]["share_token"]
        qr1 = s1["generated_reports"][0]["qr_url"]
        qr2 = s2["generated_reports"][0]["qr_url"]

        self.assertTrue(tok1 and tok2)
        self.assertNotEqual(tok1, tok2)
        self.assertTrue(qr1.startswith("https://reports.example.lab/r/"))
        self.assertNotEqual(qr1, qr2)

        # Public view works WITHOUT Authorization header
        pub1 = self.client.get(f"/api/public/reports/{tok1}")
        self.assertEqual(pub1.status_code, 200)
        p1_data = pub1.json()
        self.assertTrue(p1_data["verified"])
        self.assertEqual(p1_data["patient"]["name"], "Patient One")
        self.assertIsNone(p1_data["patient"]["phone"])  # hidden by setting!

        # Public PDF download works WITHOUT Authorization header
        pub_pdf = self.client.get(f"/api/public/reports/{tok1}/pdf")
        self.assertEqual(pub_pdf.status_code, 200)
        self.assertTrue(pub_pdf.content.startswith(b"%PDF-"))

        # Invalid token returns 404
        bad = self.client.get("/api/public/reports/not-a-valid-token-123456")
        self.assertEqual(bad.status_code, 404)

    def test_image_upload_and_manual_double_check_flow(self) -> None:
        import base64

        sheet = self._create_approved_hb_order("Image Patient", "9333333333", 13.6)
        order_id = sheet["order_id"]

        # Reject corrupted / non-image payload
        bad_up = self.client.post(
            f"/api/results/orders/{order_id}/uploads",
            json={
                "filename": "evil.txt",
                "content_type": "text/plain",
                "image_data_url": "data:text/plain;base64,bm90IGFuIGltYWdl",
            },
            headers=self.tech_headers,
        )
        self.assertEqual(bad_up.status_code, 400)

        png_b64 = base64.b64encode(_make_tiny_png()).decode("ascii")
        # Upload valid PNG without GEMINI_API_KEY -> honest manual_review_required
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            up = self.client.post(
                f"/api/results/orders/{order_id}/uploads",
                json={
                    "filename": "analyzer.png",
                    "content_type": "image/png",
                    "image_data_url": f"data:image/png;base64,{png_b64}",
                },
                headers=self.tech_headers,
            )
            self.assertEqual(up.status_code, 201)
            up_data = up.json()
            self.assertEqual(up_data["extraction_status"], "manual_review_required")
            self.assertEqual(up_data["verification_mode"], "manual_review_required")
            upload_id = up_data["id"]

            ver = self.client.post(
                f"/api/results/orders/{order_id}/uploads/{upload_id}/verify",
                headers=self.tech_headers,
            )
            self.assertEqual(ver.status_code, 200)
            self.assertEqual(ver.json()["extraction_status"], "manual_review_required")
            self.assertEqual(len(ver.json()["verification"]["checks"]), 1)

        # Technician confirms manual double-check
        conf = self.client.post(
            f"/api/results/orders/{order_id}/uploads/{upload_id}/confirm-manual",
            json={"notes": "Checked Hb 13.6 against printout."},
            headers=self.tech_headers,
        )
        self.assertEqual(conf.status_code, 200)
        self.assertEqual(conf.json()["extraction_status"], "verified")
        self.assertEqual(conf.json()["verified_by_name"], "Lab Tech")

        listing = self.client.get(
            f"/api/results/orders/{order_id}/uploads", headers=self.tech_headers
        )
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.json()), 1)

    def test_phone_qr_upload_and_auto_seed_verify_flow(self) -> None:
        import base64

        # Create a brand-new UNENTERED HB order (status: booked)
        reg = self.client.post(
            "/api/patients",
            json={
                "full_name": "Phone QR Patient",
                "date_of_birth": "1995-03-15",
                "gender": "Female",
                "phone": "9444444444",
                "test_ids": [self.hb_test_id],
            },
            headers=self.admin_headers,
        )
        self.assertEqual(reg.status_code, 201)
        order_id = reg.json()["orders"][0]["id"]

        # 1. Laptop creates temporary Phone QR upload session
        sess_res = self.client.post(
            f"/api/results/orders/{order_id}/phone-upload-session",
            headers=self.tech_headers,
        )
        self.assertEqual(sess_res.status_code, 201)
        sess = sess_res.json()
        self.assertEqual(sess["status"], "pending")
        self.assertTrue(sess["qr_svg_data_url"].startswith("data:image/svg+xml;base64,"))
        self.assertIn(f"/u/{sess['token']}", sess["upload_url"])

        # 2. Phone opens /u/{token} (no auth needed)
        info = self.client.get(f"/api/public/uploads/{sess['token']}")
        self.assertEqual(info.status_code, 200)
        self.assertEqual(info.json()["patient_name"], "Phone QR Patient")
        self.assertEqual(info.json()["status"], "pending")

        # 3. Phone snaps & uploads photo -> mock AI Vision extraction + double-check
        png_b64 = base64.b64encode(_make_tiny_png()).decode("ascii")
        fake_extract = {
            "verification_mode": "gemini_vision",
            "extraction_status": "extracted",
            "message": "Read Hb 13.8 g/dL clearly.",
            "extracted": [
                {
                    "parameter_code": "HB",
                    "parameter_name": "Haemoglobin (Hb%)",
                    "value_numeric": 13.8,
                    "value_text": None,
                    "unit_seen": "g/dL",
                    "confidence": "high",
                }
            ],
        }
        fake_verify = {
            "verification_mode": "gemini_vision",
            "status": "verified",
            "summary": "All readable values match the source image.",
            "mismatches_count": 0,
            "checks": [
                {
                    "parameter_code": "HB",
                    "parameter_name": "Haemoglobin (Hb%)",
                    "entered_value": "13.8",
                    "image_value": "13.8",
                    "status": "match",
                    "note": "Exact match",
                }
            ],
        }
        with patch("app.routers.results.extract_results_from_image", return_value=fake_extract), patch(
            "app.routers.results.verify_results_against_image", return_value=fake_verify
        ):
            up = self.client.post(
                f"/api/public/uploads/{sess['token']}",
                json={
                    "filename": "phone_hb.png",
                    "content_type": "image/png",
                    "image_data_url": f"data:image/png;base64,{png_b64}",
                },
            )
        self.assertEqual(up.status_code, 201)
        up_json = up.json()
        self.assertEqual(up_json["auto_seeded_count"], 1)
        self.assertEqual(up_json["extraction_status"], "verified")

        # 4. Verify the DB result_entries were AUTOMATICALLY seeded (no manual typing!)
        sheet = self.client.get(
            f"/api/results/orders/{order_id}", headers=self.tech_headers
        ).json()
        self.assertEqual(sheet["order_status"], "draft")
        self.assertEqual(sheet["parameters"][0]["value_numeric"], 13.8)

        # 5. Laptop poll sees status == "uploaded"
        poll = self.client.get(
            f"/api/results/orders/{order_id}/phone-upload-session/{sess['token']}",
            headers=self.tech_headers,
        )
        self.assertEqual(poll.status_code, 200)
        self.assertEqual(poll.json()["status"], "uploaded")

        # 6. Re-using the same phone upload token is rejected (409)
        dup = self.client.post(
            f"/api/public/uploads/{sess['token']}",
            json={
                "filename": "phone_hb2.png",
                "content_type": "image/png",
                "image_data_url": f"data:image/png;base64,{png_b64}",
            },
        )
        self.assertEqual(dup.status_code, 409)


if __name__ == "__main__":
    unittest.main()
