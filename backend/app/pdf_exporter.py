"""Generate downloadable Pre-Press Redline & Compliance Audit PDF certificate."""

from __future__ import annotations

import base64
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import AuditReport


def build_audit_pdf_bytes(report: AuditReport) -> bytes:
    """Create a multi-section pre-press compliance audit PDF with embedded redline image."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"FSSAI-Lens Compliance Audit {report.audit_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "SubCustom",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    h2_style = ParagraphStyle(
        "H2Custom",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=8,
        spaceAfter=4,
    )
    cell_style = ParagraphStyle("CellCustom", parent=styles["Normal"], fontSize=8, leading=10)

    story = [
        Paragraph(f"FSSAI-Lens Pre-Press Compliance Certificate ({report.audit_id})", title_style),
        Paragraph(
            f"File: <b>{report.filename}</b> | Category: <b>{report.category.upper()}</b> | "
            f"PDP Area: <b>{report.dimensions.pdp_area_cm2:.1f} cm² ({report.dimensions.pdp_tier_label})</b> | "
            f"Print Value: <b>INR {report.print_run_value_inr:,}</b>",
            sub_style,
        ),
    ]

    verdict_color = (
        colors.HexColor("#dc2626")
        if "BLOCKED" in report.print_readiness_verdict
        else (colors.HexColor("#d97706") if "CONDITIONAL" in report.print_readiness_verdict else colors.HexColor("#059669"))
    )

    summary_table = Table(
        [
            ["VERDICT", "COMPLIANCE SCORE", "FINE EXPOSURE / PRINT RISK", "ANALYSIS MODE"],
            [
                report.print_readiness_verdict,
                f"{report.compliance_score} / 100",
                report.estimated_fine_exposure_inr,
                f"{report.gemini_mode} ({report.gemini_model_used or 'local'})",
            ],
        ],
        colWidths=[48 * mm, 32 * mm, 64 * mm, 38 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TEXTCOLOR", (0, 1), (0, 1), verdict_color),
                ("FONTNAME", (0, 1), (1, 1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 6 * mm))

    # Embed redline image
    raw_b64 = report.redline_image_b64.split(",", 1)[-1]
    img_bytes = base64.b64decode(raw_b64)
    img_stream = io.BytesIO(img_bytes)
    rl_img = RLImage(img_stream)
    max_w = 180 * mm
    max_h = 95 * mm
    aspect = rl_img.imageWidth / max(rl_img.imageHeight, 1)
    draw_w = max_w
    draw_h = draw_w / aspect
    if draw_h > max_h:
        draw_h = max_h
        draw_w = draw_h * aspect
    rl_img.drawWidth = draw_w
    rl_img.drawHeight = draw_h
    story.append(Paragraph("Annotated Pre-Press Redline Proof", h2_style))
    story.append(rl_img)
    story.append(Spacer(1, 5 * mm))

    # Violations table
    story.append(Paragraph(f"Statutory & Dark-Store Violations ({len(report.violations)})", h2_style))
    if report.violations:
        rows = [["ID", "Severity", "Violation & Gazette Citation", "Measured vs Required", "Remediation"]]
        for v in report.violations:
            rows.append(
                [
                    Paragraph(f"<b>{v.id}</b>", cell_style),
                    Paragraph(f"<b>{v.severity.upper()}</b>", cell_style),
                    Paragraph(f"<b>{v.title}</b><br/><i>{v.regulation_act} — {v.gazette_clause}</i>", cell_style),
                    Paragraph(f"Measured: {v.measured_value}<br/>Required: {v.required_value}", cell_style),
                    Paragraph(v.remediation, cell_style),
                ]
            )
        v_table = Table(rows, colWidths=[14 * mm, 18 * mm, 55 * mm, 44 * mm, 51 * mm], repeatRows=1)
        v_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(v_table)
    else:
        story.append(Paragraph("Zero compliance violations detected. Label ready for press.", cell_style))

    doc.build(story)
    return buf.getvalue()
