"""Image-to-result extraction & AI double-check verification service.

Supports:
- Gemini Vision API (via httpx) when GEMINI_API_KEY is configured in environment.
- Honest fallback to structured side-by-side manual verification when no API key is configured.
  (Never fabricates AI verification results.)
"""

from __future__ import annotations

import base64
import io
import json
import os
from typing import Any

import httpx
from PIL import Image

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB


def validate_and_encode_image(raw_bytes: bytes, content_type: str | None) -> tuple[str, str, int]:
    """Validate uploaded image using Pillow and return (normalized_mime, data_url, size_bytes)."""
    if not raw_bytes:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large (maximum 8 MB).")

    norm_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if norm_mime == "image/jpg":
        norm_mime = "image/jpeg"

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt == "PNG":
                norm_mime = "image/png"
            elif fmt == "JPEG":
                norm_mime = "image/jpeg"
            elif fmt == "WEBP":
                norm_mime = "image/webp"
            else:
                raise ValueError("Unsupported image format. Please upload PNG, JPEG, or WebP.")
            img.verify()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Invalid or corrupted image file.") from exc

    if norm_mime not in ALLOWED_IMAGE_TYPES:
        raise ValueError("Unsupported image format. Please upload PNG, JPEG, or WebP.")

    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return norm_mime, f"data:{norm_mime};base64,{b64}", len(raw_bytes)


def _split_data_url(data_url: str) -> tuple[str, str]:
    header, b64_data = data_url.split(",", 1)
    mime = header.split(";")[0].replace("data:", "").strip() or "image/jpeg"
    return mime, b64_data


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _call_gemini_vision(prompt: str, data_url: str, api_key: str) -> dict[str, Any]:
    mime, b64_data = _split_data_url(data_url)
    model = os.getenv("GEMINI_VISION_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": b64_data}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        data = resp.json()

    text = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "{}")
    )
    return _extract_json_block(text)


def extract_results_from_image(
    data_url: str, expected_parameters: list[dict[str, Any]]
) -> dict[str, Any]:
    """Extract parameter values from an uploaded lab analyzer/sheet photo."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    param_list = [
        {
            "parameter_id": p["parameter_id"],
            "parameter_code": p["parameter_code"],
            "parameter_name": p["parameter_name"],
            "unit": p.get("unit"),
            "result_type": p.get("result_type"),
        }
        for p in expected_parameters
    ]

    if not api_key:
        return {
            "verification_mode": "manual_review_required",
            "extraction_status": "manual_review_required",
            "message": (
                "AI Vision key (GEMINI_API_KEY) is not configured on the server yet. "
                "Image is saved for side-by-side manual entry & verification."
            ),
            "extracted": [],
        }

    prompt = (
        "You are a careful clinical laboratory OCR assistant. Read the attached image "
        "(analyzer printout or lab worksheet) and extract ONLY values clearly visible in the image "
        "that match the expected parameter list below. Never guess unreadable numbers.\n\n"
        f"Expected parameters JSON:\n{json.dumps(param_list)}\n\n"
        "Return strict JSON with this shape:\n"
        '{"extracted": [{"parameter_id": 1, "parameter_code": "HB", "parameter_name": "Haemoglobin", '
        '"value_numeric": 13.4, "value_text": null, "unit_seen": "g/dL", "confidence": "high"}], '
        '"notes": "any legibility or quality warning"}'
    )
    try:
        parsed = _call_gemini_vision(prompt, data_url, api_key)
        items = parsed.get("extracted") if isinstance(parsed.get("extracted"), list) else []
        return {
            "verification_mode": "gemini_vision",
            "extraction_status": "extracted" if items else "manual_review_required",
            "message": parsed.get("notes") or f"Extracted {len(items)} value(s) from image.",
            "extracted": items,
        }
    except Exception as exc:
        return {
            "verification_mode": "manual_review_required",
            "extraction_status": "manual_review_required",
            "message": f"AI extraction unavailable ({exc.__class__.__name__}). Please verify manually side-by-side.",
            "extracted": [],
        }


def verify_results_against_image(
    data_url: str, current_parameters: list[dict[str, Any]]
) -> dict[str, Any]:
    """Double-check currently entered report values against the uploaded source image."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    checklist = [
        {
            "parameter_id": p["parameter_id"],
            "parameter_code": p["parameter_code"],
            "parameter_name": p["parameter_name"],
            "entered_value": (
                str(p["value_numeric"])
                if p.get("value_numeric") is not None
                else (p.get("value_text") or "")
            ),
            "unit": p.get("unit"),
        }
        for p in current_parameters
    ]

    if not api_key:
        return {
            "verification_mode": "manual_review_required",
            "status": "manual_review_required",
            "summary": (
                "AI Vision (GEMINI_API_KEY) is not configured yet. Compare the image side-by-side "
                "with the entered values below and click 'Confirm Double-Check' once verified."
            ),
            "mismatches_count": 0,
            "checks": [
                {
                    **item,
                    "status": "needs_review",
                    "image_value": None,
                    "note": "Manual visual confirmation required.",
                }
                for item in checklist
            ],
        }

    prompt = (
        "You are a strict clinical laboratory verification auditor. Double-check every entered value "
        "in the JSON below against the attached source image (analyzer printout or worksheet). "
        "Flag ANY mismatch, decimal error, wrong unit, or unreadable value.\n\n"
        f"Entered values JSON:\n{json.dumps(checklist)}\n\n"
        "Return strict JSON with this shape:\n"
        '{"overall_status": "verified" | "mismatch" | "manual_review_required", '
        '"summary": "short clinical QA summary", '
        '"checks": [{"parameter_id": 1, "parameter_code": "HB", "entered_value": "13.4", '
        '"image_value": "13.4", "status": "match" | "mismatch" | "unreadable" | "missing_in_image", '
        '"note": "short reason"}]}'
    )
    try:
        parsed = _call_gemini_vision(prompt, data_url, api_key)
        checks = parsed.get("checks") if isinstance(parsed.get("checks"), list) else []
        mismatches = sum(1 for c in checks if c.get("status") == "mismatch")
        overall = parsed.get("overall_status") or ("mismatch" if mismatches else "verified")
        if mismatches > 0:
            overall = "mismatch"
        return {
            "verification_mode": "gemini_vision",
            "status": overall,
            "summary": parsed.get("summary") or (
                f"Detected {mismatches} mismatch(es) between image and entered values."
                if mismatches
                else "All readable values match the source image."
            ),
            "mismatches_count": mismatches,
            "checks": checks,
        }
    except Exception as exc:
        return {
            "verification_mode": "manual_review_required",
            "status": "manual_review_required",
            "summary": f"AI verification unavailable ({exc.__class__.__name__}). Please verify manually.",
            "mismatches_count": 0,
            "checks": [
                {
                    **item,
                    "status": "needs_review",
                    "image_value": None,
                    "note": "Manual visual confirmation required.",
                }
                for item in checklist
            ],
        }
