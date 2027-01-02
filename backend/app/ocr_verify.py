"""Image-to-result extraction & AI / OCR double-check verification service.

Priority order:
1. Gemini Vision API (via httpx) when GEMINI_API_KEY is configured (highest accuracy,
   works on thermal printouts, handwritten sheets, angled photos, and performs AI double-check).
2. Free offline Windows Built-in OCR (Windows.Media.Ocr) with bounding-box row alignment,
   hematology analyzer alias mapping, unit conversion, and plausibility safety checks.
3. Honest manual_review_required fallback when neither engine is available.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageOps

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB

# Common thermal analyzer / printout aliases -> our catalogue parameter_code
# Value: (target_parameter_code, multiplier_when_unit_matches_or_None)
ANALYZER_ALIASES: dict[str, tuple[str, float]] = {
    "HGB": ("HB", 1.0),
    "HB": ("HB", 1.0),
    "HAEMOGLOBIN": ("HB", 1.0),
    "HEMOGLOBIN": ("HB", 1.0),
    "WBC": ("TLC", 1000.0),  # 10^9/L == thou/cumm -> multiply by 1000 for /cumm
    "TLC": ("TLC", 1.0),
    "LYM%": ("LYMPH", 1.0),
    "LVM%": ("LYMPH", 1.0),  # common OCR confusion on thermal Y->V
    "LYMPH%": ("LYMPH", 1.0),
    "LYMPH": ("LYMPH", 1.0),
    "GRAN%": ("NEUT", 1.0),
    "NEU%": ("NEUT", 1.0),
    "NEUT%": ("NEUT", 1.0),
    "NEUT": ("NEUT", 1.0),
    "MID%": ("EOS", 1.0),   # 3-part analyzer MID% mapped to Eosinophils (EOS)
    "MTD%": ("EOS", 1.0),   # common OCR confusion on thermal I->T
    "EOS%": ("EOS", 1.0),
    "EOS": ("EOS", 1.0),
    "MON%": ("MONO", 1.0),
    "MONO%": ("MONO", 1.0),
    "MONO": ("MONO", 1.0),
    "BAS%": ("BASO", 1.0),
    "BASO%": ("BASO", 1.0),
    "BASO": ("BASO", 1.0),
    "RBC": ("RBC", 1.0),
    "HCT": ("HCT", 1.0),
    "PCV": ("HCT", 1.0),
    "MCV": ("MCV", 1.0),
    "MCH": ("MCH", 1.0),
    "MCHC": ("MCHC", 1.0),
    "RDW_CV": ("RDW_CV", 1.0),
    "RDW-CV": ("RDW_CV", 1.0),
    "RDWCV": ("RDW_CV", 1.0),
    "RDW_SD": ("RDW_SD", 1.0),
    "RDW-SD": ("RDW_SD", 1.0),
    "RDWSD": ("RDW_SD", 1.0),
    "PLT": ("PLT", 1.0),
    "PLATELET": ("PLT", 1.0),
    "MPV": ("MPV", 1.0),
    "PCT": ("PCT", 1.0),
    "P_LCR": ("P_LCR", 1.0),
    "P-LCR": ("P_LCR", 1.0),
    "PLCR": ("P_LCR", 1.0),
    "P_LCC": ("P_LCC", 1.0),
    "P-LCC": ("P_LCC", 1.0),
    "PLCC": ("P_LCC", 1.0),
    "ESR": ("ESR", 1.0),
    "FBS": ("FBS", 1.0),
    "PPBS": ("PPBS", 1.0),
    "RBS": ("RBS", 1.0),
    "HBA1C": ("HBA1C", 1.0),
    "CHOL": ("CHOL", 1.0),
    "TGL": ("TGL", 1.0),
    "TG": ("TGL", 1.0),
    "HDL": ("HDL", 1.0),
    "LDL": ("LDL", 1.0),
    "VLDL": ("VLDL", 1.0),
    "SGPT": ("SGPT", 1.0),
    "ALT": ("SGPT", 1.0),
    "SGOT": ("SGOT", 1.0),
    "AST": ("SGOT", 1.0),
    "ALP": ("ALP", 1.0),
    "TBIL": ("TBIL", 1.0),
    "DBIL": ("DBIL", 1.0),
    "IBIL": ("IBIL", 1.0),
    "UREA": ("UREA", 1.0),
    "BUN": ("BUN", 1.0),
    "CREAT": ("CREAT", 1.0),
    "CREA": ("CREAT", 1.0),
    "URIC": ("URIC", 1.0),
    "NA": ("NA", 1.0),
    "K": ("K", 1.0),
    "CL": ("CL", 1.0),
    "T3": ("T3", 1.0),
    "T4": ("T4", 1.0),
    "TSH": ("TSH", 1.0),
    "CRP": ("CRP", 1.0),
}

# Broad physiological plausibility bounds to catch OCR decimal-drop bugs (e.g. 27.6 -> 776)
PLAUSIBILITY_BOUNDS: dict[str, tuple[float, float]] = {
    "HB": (2.0, 25.0),
    "TLC": (200.0, 250000.0),
    "LYMPH": (0.0, 100.0),
    "NEUT": (0.0, 100.0),
    "EOS": (0.0, 100.0),
    "MONO": (0.0, 100.0),
    "BASO": (0.0, 100.0),
    "RBC": (0.5, 10.0),
    "HCT": (10.0, 75.0),
    "MCV": (40.0, 150.0),
    "MCH": (10.0, 60.0),
    "MCHC": (15.0, 45.0),
    "RDW_CV": (8.0, 35.0),
    "RDW_SD": (20.0, 100.0),
    "PLT": (5.0, 2000.0),
    "PCT": (0.01, 2.0),
    "MPV": (4.0, 20.0),
    "P_LCR": (5.0, 80.0),
    "P_LCC": (5.0, 500.0),
    "ESR": (0.0, 160.0),
    "HBA1C": (2.5, 20.0),
    "PH": (4.0, 9.5),
    "SP_GR": (1.0, 1.05),
    "K": (1.0, 12.0),
    "NA": (90.0, 190.0),
    "CL": (50.0, 150.0),
}

_WIN_OCR_SCRIPT = r"""
param([string]$ImagePath)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
Function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImagePath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage("en-US")
}
$ocr = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$words = @()
foreach ($line in $ocr.Lines) {
    foreach ($w in $line.Words) {
        $words += @{
            text = $w.Text
            x = [math]::Round($w.BoundingRect.X, 1)
            y = [math]::Round($w.BoundingRect.Y, 1)
            h = [math]::Round($w.BoundingRect.Height, 1)
        }
    }
}
$words | ConvertTo-Json -Compress
"""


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


def _run_windows_ocr_words(data_url: str) -> list[dict[str, Any]]:
    """Run free offline Windows.Media.Ocr and return word boxes [{text, x, y, h}]."""
    if sys.platform != "win32":
        return []
    _, b64_data = _split_data_url(data_url)
    raw = base64.b64decode(b64_data)

    with tempfile.TemporaryDirectory() as tmpdir:
        img_path = Path(tmpdir) / "ocr_input.png"
        # Auto-orient from phone EXIF & convert to crisp grayscale PNG for better OCR accuracy
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img).convert("L")
            # Upscale small thermal strips slightly for clearer decimal points
            if max(img.size) < 1600:
                scale = 1600 / max(img.size)
                img = img.resize(
                    (int(img.width * scale), int(img.height * scale)),
                    Image.Resampling.LANCZOS,
                )
            img.save(img_path, format="PNG")

        script_path = Path(tmpdir) / "run_ocr.ps1"
        script_path.write_text(_WIN_OCR_SCRIPT, encoding="utf-8")

        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-ImagePath",
                str(img_path),
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        parsed = json.loads(proc.stdout.strip())
        if isinstance(parsed, dict):
            return [parsed]
        return parsed if isinstance(parsed, list) else []


def _group_words_into_rows(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group OCR word boxes into horizontal rows using Y-center tolerance."""
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (float(w["y"]), float(w["x"])))
    heights = [float(w.get("h") or 12.0) for w in sorted_words]
    median_h = sorted(heights)[len(heights) // 2] if heights else 14.0
    tol = max(10.0, median_h * 0.68)

    rows: list[list[dict[str, Any]]] = []
    for w in sorted_words:
        wy = float(w["y"]) + float(w.get("h") or 0) * 0.5
        placed = False
        for row in rows:
            ry = sum(float(rw["y"]) + float(rw.get("h") or 0) * 0.5 for rw in row) / len(row)
            if abs(wy - ry) <= tol:
                row.append(w)
                placed = True
                break
        if not placed:
            rows.append([w])

    for row in rows:
        row.sort(key=lambda w: float(w["x"]))
    return rows


def _parse_numeric_token(token: str) -> float | None:
    cleaned = token.strip().replace(",", ".")
    if not re.match(r"^\d+(\.\d+)?$", cleaned):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_with_windows_ocr(
    data_url: str, expected_parameters: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract parameter values from image using local Windows OCR + row alignment."""
    words = _run_windows_ocr_words(data_url)
    if not words:
        return [], []

    expected_by_code = {
        str(p["parameter_code"]).upper(): p for p in expected_parameters
    }
    rows = _group_words_into_rows(words)
    found_by_code: dict[str, dict[str, Any]] = {}
    row_codes: list[str | None] = []
    warnings: list[str] = []

    for row in rows:
        if len(row) < 2:
            row_codes.append(None)
            continue
        label_raw = row[0]["text"].strip().upper().replace(" ", "")
        start_idx = 1
        if (
            label_raw not in ANALYZER_ALIASES
            and label_raw not in expected_by_code
            and len(row) >= 3
        ):
            combined = (row[0]["text"] + row[1]["text"]).strip().upper().replace(" ", "")
            if combined in ANALYZER_ALIASES or combined in expected_by_code:
                label_raw = combined
                start_idx = 2
        if label_raw not in ANALYZER_ALIASES and label_raw not in expected_by_code:
            row_codes.append(None)
            continue
        target_code, mult = ANALYZER_ALIASES.get(label_raw, (label_raw, 1.0))
        param = expected_by_code.get(target_code)
        if param is None or target_code in found_by_code:
            row_codes.append(target_code if param is not None else None)
            continue

        # Find first numeric token to the right of the label
        val_num: float | None = None
        for tok in row[start_idx:]:
            num = _parse_numeric_token(tok["text"])
            if num is not None:
                val_num = num
                break
        if val_num is None:
            warnings.append(f"{label_raw}: unreadable value")
            row_codes.append(target_code)
            continue

        # Unit conversion (e.g. WBC 12.5 10^9/L -> TLC 12500 /cumm)
        final_num = round(val_num * mult, 3) if mult != 1.0 else val_num
        if isinstance(final_num, float) and final_num.is_integer():
            final_num = float(int(final_num))

        # Plausibility safety check against decimal drops (e.g., 27.6 -> 776)
        bounds = PLAUSIBILITY_BOUNDS.get(target_code)
        if bounds is not None and not (bounds[0] <= final_num <= bounds[1]):
            warnings.append(
                f"{param['parameter_name']}: skipped suspicious OCR reading ({val_num:g}) — please verify manually"
            )
            row_codes.append(target_code)
            continue

        found_by_code[target_code] = {
            "parameter_id": param["parameter_id"],
            "parameter_code": param["parameter_code"],
            "parameter_name": param["parameter_name"],
            "value_numeric": final_num,
            "value_text": None,
            "unit_seen": param.get("unit"),
            "confidence": "medium",
        }
        row_codes.append(target_code)

    # Contextual recovery for standard 3-part CBC strip rows whose far-left label OCR dropped:
    # - Between RBC and HCT (with g/dL or value in 4..22) -> HGB (HB)
    # - Between MPV and P_LCR/P_LCC (single value in 0.05..1.0) -> PCT
    for i, row in enumerate(rows):
        if row_codes[i] is not None:
            continue
        prev_code = next((row_codes[j] for j in range(i - 1, -1, -1) if row_codes[j]), None)
        next_code = next((row_codes[j] for j in range(i + 1, len(rows)) if row_codes[j]), None)

        if "HB" not in found_by_code and "HB" in expected_by_code and prev_code == "RBC" and next_code == "HCT":
            for tok in row:
                num = _parse_numeric_token(tok["text"])
                if num is not None and 4.0 <= num <= 22.0:
                    p = expected_by_code["HB"]
                    found_by_code["HB"] = {
                        "parameter_id": p["parameter_id"],
                        "parameter_code": p["parameter_code"],
                        "parameter_name": p["parameter_name"],
                        "value_numeric": num,
                        "value_text": None,
                        "unit_seen": p.get("unit"),
                        "confidence": "low",
                    }
                    warnings.append(f"HB ({num:g}): label missed by OCR, recovered between RBC & HCT — verify")
                    break

        if (
            "PCT" not in found_by_code
            and "PCT" in expected_by_code
            and prev_code == "MPV"
            and next_code in ("P_LCR", "P_LCC")
        ):
            for tok in row:
                num = _parse_numeric_token(tok["text"])
                if num is not None and 0.05 <= num <= 1.0:
                    p = expected_by_code["PCT"]
                    found_by_code["PCT"] = {
                        "parameter_id": p["parameter_id"],
                        "parameter_code": p["parameter_code"],
                        "parameter_name": p["parameter_name"],
                        "value_numeric": num,
                        "value_text": None,
                        "unit_seen": p.get("unit"),
                        "confidence": "low",
                    }
                    warnings.append(f"PCT ({num:g}): label missed by OCR, recovered between MPV & P_LCR — verify")
                    break

    # Auto-calculate Monocytes (MONO) as remainder of 100 - (LYMPH + EOS + NEUT) when all 3 are present
    if (
        "MONO" in expected_by_code
        and "MONO" not in found_by_code
        and all(k in found_by_code for k in ("LYMPH", "EOS", "NEUT"))
    ):
        lym = float(found_by_code["LYMPH"]["value_numeric"] or 0)
        eos = float(found_by_code["EOS"]["value_numeric"] or 0)
        neut = float(found_by_code["NEUT"]["value_numeric"] or 0)
        rem = round(100.0 - (lym + eos + neut), 2)
        if 0.0 <= rem <= 100.0:
            if rem == -0.0:
                rem = 0.0
            p = expected_by_code["MONO"]
            found_by_code["MONO"] = {
                "parameter_id": p["parameter_id"],
                "parameter_code": p["parameter_code"],
                "parameter_name": p["parameter_name"],
                "value_numeric": rem,
                "value_text": None,
                "unit_seen": p.get("unit"),
                "confidence": "medium",
            }
            warnings.append(f"MONO ({rem:g}%): auto-calculated as 100 - (LYMPH + EOS + NEUT)")

    return list(found_by_code.values()), warnings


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

    # 1. Preferred: Gemini Vision AI when configured
    if api_key:
        prompt = (
            "You are a careful clinical laboratory OCR assistant. Read the attached image "
            "(analyzer printout or lab worksheet) and extract ONLY values clearly visible in the image "
            "that match the expected parameter list below. Convert WBC in 10^9/L to /cumm by multiplying by 1000 "
            "if the expected TLC unit is /cumm. Map HGB->HB, LYM%->LYMPH, GRAN%->NEUT. Never guess unreadable numbers.\n\n"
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
        except Exception:
            pass  # Fall through cleanly to local Windows OCR

    # 2. Automatic free offline fallback: Windows Built-in OCR
    try:
        items, warnings = _extract_with_windows_ocr(data_url, expected_parameters)
        if items:
            msg = f"Local OCR extracted {len(items)} value(s) automatically."
            if warnings:
                msg += " Skipped/check: " + "; ".join(warnings[:4])
            return {
                "verification_mode": "windows_ocr",
                "extraction_status": "extracted",
                "message": msg,
                "extracted": items,
            }
        if warnings:
            return {
                "verification_mode": "windows_ocr",
                "extraction_status": "manual_review_required",
                "message": "OCR could not safely read values: " + "; ".join(warnings[:4]),
                "extracted": [],
            }
    except Exception:
        pass

    return {
        "verification_mode": "manual_review_required",
        "extraction_status": "manual_review_required",
        "message": (
            "Could not auto-extract values automatically. Image is saved for side-by-side manual entry & verification "
            "(set GEMINI_API_KEY for best thermal-printout AI accuracy)."
        ),
        "extracted": [],
    }


def verify_results_against_image(
    data_url: str, current_parameters: list[dict[str, Any]]
) -> dict[str, Any]:
    """Double-check currently entered/seeded report values against the uploaded source image."""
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

    # 1. Preferred: Gemini Vision AI verification
    if api_key:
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
        except Exception:
            pass

    # 2. Local Windows OCR cross-check fallback
    try:
        ocr_items, warnings = _extract_with_windows_ocr(data_url, current_parameters)
        if ocr_items:
            ocr_map = {str(i["parameter_code"]).upper(): i for i in ocr_items}
            checks = []
            mismatches = 0
            matched = 0
            for item in checklist:
                code = str(item["parameter_code"]).upper()
                entered_str = item["entered_value"]
                ocr_item = ocr_map.get(code)
                if ocr_item is None:
                    checks.append({
                        **item,
                        "status": "needs_review",
                        "image_value": None,
                        "note": "Not clearly read by offline OCR — verify visually.",
                    })
                    continue
                img_val = ocr_item["value_numeric"]
                img_str = f"{img_val:g}" if isinstance(img_val, (int, float)) else str(img_val or "")
                try:
                    same = entered_str != "" and abs(float(entered_str) - float(img_val)) < 1e-3
                except (TypeError, ValueError):
                    same = entered_str.strip().lower() == img_str.strip().lower()
                if same:
                    matched += 1
                    checks.append({
                        **item,
                        "status": "match",
                        "image_value": img_str,
                        "note": "Matched offline OCR reading.",
                    })
                else:
                    mismatches += 1
                    checks.append({
                        **item,
                        "status": "mismatch",
                        "image_value": img_str,
                        "note": "Differs from offline OCR reading — please verify.",
                    })
            summary = (
                f"Offline OCR matched {matched} value(s)"
                + (f", found {mismatches} mismatch(es)." if mismatches else ".")
                + " Please do a quick visual check before approving (set GEMINI_API_KEY for full AI verification)."
            )
            return {
                "verification_mode": "windows_ocr",
                "status": "mismatch" if mismatches else "manual_review_required",
                "summary": summary,
                "mismatches_count": mismatches,
                "checks": checks,
            }
    except Exception:
        pass

    return {
        "verification_mode": "manual_review_required",
        "status": "manual_review_required",
        "summary": (
            "Compare the image side-by-side with the entered values below and click "
            "'Confirm Manual Check' once verified."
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
