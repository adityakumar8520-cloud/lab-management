"""Professional multi-page pathology PDF report generator using ReportLab.

Clean diagnostic report layout featuring:
- Configurable laboratory header branding, address, accreditation, and contact line (blank when unconfigured)
- Boxed Patient / Order / Report / Doctor / Sample metadata grid
- Department-grouped & panel-grouped results table (Parameter | Value | Flag | Unit | Biological Ref. Interval)
- Clear visual highlighting for Low / High / Critical / Abnormal values
- Multi-page pagination with repeating header & footer (Page X of Y)
- Authorized pathologist signature block & clinical disclaimer
"""

from __future__ import annotations

import base64
import io
from datetime import datetime
from typing import Any

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

NAVY = colors.HexColor("#0f172a")
TEAL = colors.HexColor("#0f766e")
SLATE_LIGHT = colors.HexColor("#f8fafc")
SLATE_BORDER = colors.HexColor("#cbd5e1")
SLATE_TEXT = colors.HexColor("#475569")
CRIMSON = colors.HexColor("#b91c1c")
AMBER = colors.HexColor("#b45309")
GREEN = colors.HexColor("#047857")
GROUP_BG = colors.HexColor("#e2e8f0")
DEPT_BG = colors.HexColor("#0f172a")

FLAG_LABELS = {
    "low": "LOW (L)",
    "high": "HIGH (H)",
    "critical_low": "CRIT LOW",
    "critical_high": "CRIT HIGH",
    "abnormal": "ABNORMAL",
    "normal": "Normal",
}


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas adding 'Page X of Y' and footer line on every page."""

    def __init__(self, *args: Any, report_meta: dict[str, Any] | None = None, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._report_meta = report_meta or {}

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int) -> None:
        width, _height = A4
        self.saveState()
        self.setStrokeColor(SLATE_BORDER)
        self.setLineWidth(0.5)
        self.line(14 * mm, 16 * mm, width - 14 * mm, 16 * mm)

        self.setFont("Helvetica", 7.5)
        self.setFillColor(SLATE_TEXT)
        report_code = self._report_meta.get("report_code", "")
        generated_at = self._report_meta.get("generated_at", "")
        footer_note = self._report_meta.get("footer_note") or "Electronically generated laboratory report."
        self.drawString(14 * mm, 11.5 * mm, f"{report_code}  |  {footer_note}")
        self.drawRightString(
            width - 14 * mm,
            11.5 * mm,
            f"Generated: {generated_at}  |  Page {self._pageNumber} of {total_pages}",
        )
        self.restoreState()


def _fmt_dt(value: Any) -> str:
    if not value:
        return "—"
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt.strftime("%d-%b-%Y %I:%M %p")
        except ValueError:
            return value
    if isinstance(value, datetime):
        return value.strftime("%d-%b-%Y %I:%M %p")
    return str(value)


def _decode_logo(data_url: str | None) -> io.BytesIO | None:
    if not data_url or "," not in data_url:
        return None
    if "svg" in data_url[:40].lower():
        return None
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1])
        return io.BytesIO(raw)
    except Exception:
        return None


def _display_value(row: dict[str, Any]) -> str:
    if row.get("value_numeric") is not None:
        num = row["value_numeric"]
        if isinstance(num, float) and num.is_integer():
            return str(int(num))
        return f"{num:g}" if isinstance(num, (int, float)) else str(num)
    if row.get("value_text"):
        return str(row["value_text"])
    return "Pending"


def _resolve_accent_color(hex_value: Any):
    if isinstance(hex_value, str):
        v = hex_value.strip()
        if len(v) == 7 and v.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in v[1:]):
            try:
                return colors.HexColor(v)
            except Exception:
                pass
    return TEAL


def _make_qr_drawing(url: str, size_mm: float = 20.0) -> Drawing:
    """Create a crisp vector QR code Drawing pointing to the unique report verification URL."""
    qr = QrCodeWidget(url)
    bounds = qr.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    size_pt = size_mm * mm
    drawing = Drawing(
        size_pt,
        size_pt,
        transform=[size_pt / w, 0, 0, size_pt / h, 0, 0],
    )
    drawing.add(qr)
    return drawing


def build_lab_report_pdf(snapshot: dict[str, Any], *, is_draft: bool = False) -> bytes:
    """Render a multi-page A4 pathology report PDF from a structured snapshot dict."""
    lab = snapshot.get("lab", {})
    accent = _resolve_accent_color(lab.get("report_accent_color"))
    header_style = (lab.get("report_header_style") or "classic").strip().lower()
    try:
        top_margin_val = float(lab.get("letterhead_top_margin_mm") or 14.0)
    except (TypeError, ValueError):
        top_margin_val = 14.0
    top_margin_val = max(8.0, min(60.0, top_margin_val))

    buf = io.BytesIO()
    report_code = snapshot.get("report_code", "")
    lab_name_meta = (lab.get("lab_name") or "").strip()
    pdf_title = f"{lab_name_meta} Report {report_code}".strip() if lab_name_meta else f"Laboratory Report {report_code}".strip()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=top_margin_val * mm,
        bottomMargin=22 * mm,
        title=pdf_title,
    )

    styles = getSampleStyleSheet()
    is_centered = header_style == "centered"
    text_align = 1 if is_centered else 0
    lab_name_style = ParagraphStyle(
        "LabName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15 if header_style == "minimal" else 18,
        leading=18 if header_style == "minimal" else 21,
        textColor=NAVY,
        alignment=text_align,
        spaceAfter=1,
    )
    tagline_style = ParagraphStyle(
        "Tagline",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=accent,
        alignment=text_align,
    )
    meta_small = ParagraphStyle(
        "MetaSmall",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.8,
        leading=10.5,
        textColor=SLATE_TEXT,
    )
    meta_header_small = ParagraphStyle(
        "MetaHeaderSmall",
        parent=meta_small,
        alignment=text_align,
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=10.5,
        textColor=NAVY,
    )
    cell_bold = ParagraphStyle(
        "CellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=7.5,
        leading=10,
        textColor=SLATE_TEXT,
    )

    lab = snapshot.get("lab", {})
    patient = snapshot.get("patient", {})
    order = snapshot.get("order", {})
    parameters: list[dict[str, Any]] = snapshot.get("parameters", [])
    report_code = snapshot.get("report_code") or order.get("order_code", "")
    generated_str = _fmt_dt(snapshot.get("generated_at") or datetime.now())

    story: list[Any] = []

    # 1. Header Banner (completely configurable — blank when unconfigured or preprinted)
    logo_stream = _decode_logo(lab.get("logo_data_url"))
    addr_parts = [
        p.strip()
        for p in [lab.get("address"), lab.get("city"), lab.get("state")]
        if p and str(p).strip()
    ]
    if lab.get("pin_code") and str(lab.get("pin_code")).strip():
        if addr_parts:
            addr_parts[-1] = f"{addr_parts[-1]} - {str(lab.get('pin_code')).strip()}"
        else:
            addr_parts.append(str(lab.get("pin_code")).strip())
    full_address = ", ".join(addr_parts)

    contact_parts = [p for p in [lab.get("phone"), lab.get("email"), lab.get("website")] if p]
    reg_parts = [p for p in [lab.get("registration_number"), lab.get("accreditation_info")] if p]
    lab_name = (lab.get("lab_name") or "").strip()
    tagline = (lab.get("tagline") or "").strip()

    left_header: list[Any] = []
    if lab_name:
        left_header.append(Paragraph(lab_name, lab_name_style))
    if tagline and header_style != "minimal":
        left_header.append(Paragraph(tagline, tagline_style))
    if full_address:
        left_header.append(Paragraph(full_address, meta_header_small))
    if contact_parts:
        left_header.append(Paragraph("  |  ".join(contact_parts), meta_header_small))
    if reg_parts and header_style != "minimal":
        left_header.append(Paragraph("  |  ".join(reg_parts), meta_header_small))

    if header_style == "preprinted":
        # Reserve clean space for pre-printed stationery letterhead.
        story.append(Spacer(1, 10 * mm))
    elif is_centered:
        if logo_stream is not None:
            try:
                logo_img = Image(logo_stream, width=20 * mm, height=20 * mm, kind="proportional")
                logo_img.hAlign = "CENTER"
                story.append(logo_img)
                story.append(Spacer(1, 2))
            except Exception:
                pass
        if left_header:
            story.extend(left_header)
        else:
            story.append(Spacer(1, 14 * mm))
    elif logo_stream is not None and left_header:
        try:
            logo_img = Image(logo_stream, width=22 * mm, height=22 * mm, kind="proportional")
            header_tbl = Table([[logo_img, left_header]], colWidths=[26 * mm, 156 * mm])
            header_tbl.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(header_tbl)
        except Exception:
            story.extend(left_header)
    elif logo_stream is not None:
        try:
            logo_img = Image(logo_stream, width=24 * mm, height=24 * mm, kind="proportional")
            story.append(logo_img)
        except Exception:
            story.append(Spacer(1, 18 * mm))
    elif left_header:
        story.extend(left_header)
    else:
        # Clean blank letterhead area when no laboratory branding is configured.
        story.append(Spacer(1, 18 * mm))

    story.append(HRFlowable(width="100%", thickness=2, color=accent, spaceBefore=2, spaceAfter=6))

    if is_draft:
        draft_banner = Table(
            [[Paragraph("<b>DRAFT / PROVISIONAL REPORT — NOT APPROVED FOR CLINICAL USE</b>",
                        ParagraphStyle("Draft", parent=cell_bold, textColor=AMBER, alignment=1))]],
            colWidths=[182 * mm],
        )
        draft_banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")),
                    ("BOX", (0, 0), (-1, -1), 0.8, AMBER),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(draft_banner)
        story.append(Spacer(1, 5))

    # 2. Patient & Report Metadata Box
    age_sex = f"{patient.get('age') if patient.get('age') is not None else '—'} Yrs / {patient.get('gender', '—')}"
    sample_codes = ", ".join(order.get("sample_codes") or []) or "—"

    show_specimen = lab.get("show_specimen_on_report", True)
    meta_rows = [
        [
            Paragraph("<b>Patient Name</b>", meta_small),
            Paragraph(f"<b>{patient.get('name', '—')}</b>", cell_bold),
            Paragraph("<b>Report ID</b>", meta_small),
            Paragraph(f"<b>{report_code}</b>", cell_bold),
        ],
        [
            Paragraph("<b>Patient ID</b>", meta_small),
            Paragraph(str(patient.get("code", "—")), cell_style),
            Paragraph("<b>Order ID</b>", meta_small),
            Paragraph(str(order.get("order_code", "—")), cell_style),
        ],
        [
            Paragraph("<b>Age / Sex</b>", meta_small),
            Paragraph(age_sex, cell_style),
            Paragraph("<b>Sample ID(s)</b>" if show_specimen else "<b>Report Status</b>", meta_small),
            Paragraph(sample_codes if show_specimen else ("Provisional" if is_draft else "Verified"), cell_style),
        ],
        [
            Paragraph("<b>Referring Doctor</b>", meta_small),
            Paragraph(str(order.get("referring_doctor", "Walk-in / Self-referred")), cell_style),
            Paragraph("<b>Collection Date</b>" if show_specimen else "<b>Order Date</b>", meta_small),
            Paragraph(_fmt_dt(order.get("collection_date")) if show_specimen else generated_str, cell_style),
        ],
        [
            Paragraph("<b>Phone</b>", meta_small),
            Paragraph(
                str(patient.get("phone", "—")) if lab.get("show_patient_phone_on_report", True) else "Hidden",
                cell_style,
            ),
            Paragraph("<b>Report Date</b>", meta_small),
            Paragraph(generated_str, cell_style),
        ],
    ]
    meta_tbl = Table(meta_rows, colWidths=[30 * mm, 61 * mm, 30 * mm, 61 * mm])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SLATE_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.75, NAVY),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, SLATE_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 8))

    # 3. Results grouped by Department -> Test -> Sub-group
    dept_order: list[str] = []
    by_dept: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in parameters:
        dept = row.get("department") or "LABORATORY INVESTIGATIONS"
        test_name = row.get("test_name") or row.get("test_code") or "Test"
        if dept not in by_dept:
            by_dept[dept] = {}
            dept_order.append(dept)
        by_dept[dept].setdefault(test_name, []).append(row)

    for dept in dept_order:
        dept_bar = Table(
            [[Paragraph(f"<b>DEPARTMENT OF {dept.upper()}</b>",
                        ParagraphStyle("Dept", parent=cell_bold, textColor=colors.white, fontSize=9, alignment=1))]],
            colWidths=[182 * mm],
        )
        dept_bar.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), DEPT_BG),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(dept_bar)

        for test_name, rows in by_dept[dept].items():
            table_data: list[list[Any]] = [
                [
                    Paragraph("<b>TEST / INVESTIGATION</b>", cell_bold),
                    Paragraph("<b>OBSERVED VALUE</b>", ParagraphStyle("C", parent=cell_bold, alignment=1)),
                    Paragraph("<b>FLAG</b>", ParagraphStyle("F", parent=cell_bold, alignment=1)),
                    Paragraph("<b>UNIT</b>", ParagraphStyle("U", parent=cell_bold, alignment=1)),
                    Paragraph("<b>BIOLOGICAL REF. INTERVAL</b>", cell_bold),
                ]
            ]
            styles_cmds: list[Any] = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, NAVY),
                ("BOX", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]

            # Test heading row
            row_idx = 1
            table_data.append(
                [Paragraph(f"<b>{test_name}</b>", ParagraphStyle("TH", parent=cell_bold, textColor=TEAL, fontSize=8.8)), "", "", "", ""]
            )
            styles_cmds.append(("SPAN", (0, row_idx), (-1, row_idx)))
            styles_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), colors.HexColor("#f0fdfa")))
            styles_cmds.append(("LINEBELOW", (0, row_idx), (-1, row_idx), 0.4, colors.HexColor("#99f6e4")))
            row_idx += 1

            last_group: str | None = None
            for param in rows:
                grp = param.get("group_name")
                if grp and grp != last_group:
                    table_data.append(
                        [Paragraph(f"<b>{grp}</b>", ParagraphStyle("G", parent=cell_bold, fontSize=7.8, textColor=NAVY)), "", "", "", ""]
                    )
                    styles_cmds.append(("SPAN", (0, row_idx), (-1, row_idx)))
                    styles_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), GROUP_BG))
                    row_idx += 1
                    last_group = grp
                elif not grp:
                    last_group = None

                val_str = _display_value(param)
                flag = (param.get("flag") or "").lower()
                is_abnormal = flag in ("low", "high", "critical_low", "critical_high", "abnormal")
                flag_label = FLAG_LABELS.get(flag, "")
                if flag in ("critical_low", "critical_high"):
                    flag_color = CRIMSON
                elif flag in ("low", "high", "abnormal"):
                    flag_color = CRIMSON
                elif flag == "normal":
                    flag_color = GREEN
                else:
                    flag_color = SLATE_TEXT

                val_style = ParagraphStyle(
                    f"V{row_idx}",
                    parent=cell_bold if is_abnormal else cell_style,
                    alignment=1,
                    textColor=CRIMSON if is_abnormal else NAVY,
                )
                flag_style = ParagraphStyle(
                    f"FL{row_idx}",
                    parent=cell_bold if is_abnormal else cell_style,
                    alignment=1,
                    textColor=flag_color,
                    fontSize=7.4,
                )
                unit_str = param.get("unit") or "—"
                ref_str = param.get("reference_text") or "— (Not configured)"

                p_name = param.get("parameter_name") or ""
                if grp:
                    p_name = f"&nbsp;&nbsp;&nbsp;{p_name}"

                table_data.append(
                    [
                        Paragraph(p_name, cell_style),
                        Paragraph(val_str, val_style),
                        Paragraph(flag_label, flag_style),
                        Paragraph(unit_str, ParagraphStyle("UC", parent=cell_style, alignment=1)),
                        Paragraph(ref_str, meta_small),
                    ]
                )
                styles_cmds.append(("LINEBELOW", (0, row_idx), (-1, row_idx), 0.25, colors.HexColor("#e2e8f0")))
                if is_abnormal:
                    styles_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), colors.HexColor("#fef2f2")))
                row_idx += 1

            tbl = Table(
                table_data,
                colWidths=[68 * mm, 28 * mm, 22 * mm, 22 * mm, 42 * mm],
                repeatRows=1,
            )
            styles_cmds.append(("NOSPLIT", (0, 0), (-1, -1)))
            tbl.setStyle(TableStyle(styles_cmds))
            story.append(tbl)
            story.append(Spacer(1, 6))

    # 4. End of Report + Disclaimer + Signature Block
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "*** End of Report ***",
            ParagraphStyle("End", parent=cell_bold, alignment=1, fontSize=8.2, textColor=SLATE_TEXT),
        )
    )
    story.append(Spacer(1, 6))

    if lab.get("report_header_note"):
        story.append(Paragraph(lab["report_header_note"], meta_small))
        story.append(Spacer(1, 3))

    disclaimer_text = lab.get("report_disclaimer") or (
        "Clinical correlation is recommended. Biological reference intervals must be clinically verified by the laboratory "
        "and interpreted by a qualified physician."
    )
    story.append(Paragraph(f"Note: {disclaimer_text}", disclaimer_style))
    story.append(Spacer(1, 14))

    signatory_name = (
        (snapshot.get("approved_by_name") or lab.get("default_signatory_name") or "").strip()
    )
    signatory_qual = (
        (snapshot.get("approved_by_qualification") or lab.get("default_signatory_qualification") or "").strip()
    )
    signatory_desig = (
        (snapshot.get("approved_by_designation") or lab.get("default_signatory_designation") or "").strip()
    )
    signatory_reg = (
        (lab.get("default_signatory_reg_no") or "").strip()
    )
    sig_img_stream = _decode_logo(lab.get("default_signatory_signature_data_url"))

    right_sig_lines: list[str] = []
    if signatory_name:
        right_sig_lines.append(f"<b>{signatory_name}</b>")
    if signatory_qual:
        right_sig_lines.append(signatory_qual)
    if signatory_desig:
        right_sig_lines.append(signatory_desig)
    if signatory_reg:
        right_sig_lines.append(f"Reg. No.: {signatory_reg}")
    if snapshot.get("approved_at"):
        right_sig_lines.append(f"<i>Approved on: {_fmt_dt(snapshot.get('approved_at'))}</i>")

    right_cell_items: list[Any] = []
    if sig_img_stream is not None:
        try:
            sig_img = Image(sig_img_stream, width=30 * mm, height=12 * mm, kind="proportional")
            sig_img.hAlign = "RIGHT"
            right_cell_items.append(sig_img)
        except Exception:
            right_cell_items.append(Spacer(1, 10 * mm))
    else:
        right_cell_items.append(Spacer(1, 10 * mm))

    if right_sig_lines:
        right_cell_items.append(
            Paragraph(
                "<br/>".join(right_sig_lines),
                ParagraphStyle("Sig", parent=meta_small, alignment=2),
            )
        )
    else:
        # Leave signatory block cleanly blank when unconfigured.
        right_cell_items.append(Spacer(1, 8 * mm))

    show_qr = bool(lab.get("show_qr_code_on_report", True))
    qr_url = (snapshot.get("qr_url") or "").strip()
    center_cell: list[Any] = []
    if show_qr and qr_url and not is_draft:
        try:
            qr_drawing = _make_qr_drawing(qr_url, size_mm=19.0)
            qr_drawing.hAlign = "CENTER"
            center_cell.append(qr_drawing)
            center_cell.append(
                Paragraph(
                    "Scan to verify /<br/>view online report",
                    ParagraphStyle("QrCaption", parent=meta_small, fontSize=6.8, leading=8.5, alignment=1),
                )
            )
        except Exception:
            center_cell.append(Spacer(1, 10 * mm))

    if center_cell:
        sig_table = Table(
            [
                [
                    Paragraph("Checked By<br/><br/>______________________<br/>Lab Technician", meta_small),
                    center_cell,
                    right_cell_items,
                ]
            ],
            colWidths=[65 * mm, 52 * mm, 65 * mm],
        )
    else:
        sig_table = Table(
            [
                [
                    Paragraph("Checked By<br/><br/>______________________<br/>Lab Technician", meta_small),
                    right_cell_items,
                ]
            ],
            colWidths=[91 * mm, 91 * mm],
        )
    sig_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(sig_table)

    report_meta = {
        "report_code": report_code,
        "generated_at": generated_str,
        "footer_note": lab.get("report_footer_note") or "",
    }

    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: NumberedCanvas(*args, report_meta=report_meta, **kwargs),
    )
    return buf.getvalue()
