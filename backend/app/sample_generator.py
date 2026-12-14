"""Generate realistic vector PDF packaging die-line samples with CutContour & Fold marks."""

from __future__ import annotations

import io
from functools import lru_cache

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def _draw_dieline_frame(c: canvas.Canvas, w_mm: float, h_mm: float, trim_margin_mm: float = 5.0) -> None:
    """Draw Adobe Illustrator-style CutContour (magenta) and Fold/Crease (cyan) strokes."""
    # Outer bleed
    c.saveState()
    c.setStrokeColor(colors.Color(0.85, 0.0, 0.65))  # Magenta CutContour
    c.setLineWidth(0.75)
    c.rect(trim_margin_mm * mm, trim_margin_mm * mm, (w_mm - 2 * trim_margin_mm) * mm, (h_mm - 2 * trim_margin_mm) * mm)

    # Cyan crease / safety fold lines
    c.setStrokeColor(colors.Color(0.0, 0.72, 0.88))
    c.setDash(3, 2)
    c.setLineWidth(0.5)
    c.rect(
        (trim_margin_mm + 4) * mm,
        (trim_margin_mm + 4) * mm,
        (w_mm - 2 * (trim_margin_mm + 4)) * mm,
        (h_mm - 2 * (trim_margin_mm + 4)) * mm,
    )
    c.restoreState()


def _draw_ean13_bars(c: canvas.Canvas, x_mm: float, y_mm: float, w_mm: float, h_mm: float, digits: str) -> None:
    """Draw a realistic high-contrast GS1 EAN-13 barcode box."""
    c.saveState()
    c.setFillColor(colors.white)
    c.rect(x_mm * mm, y_mm * mm, w_mm * mm, h_mm * mm, fill=1, stroke=0)

    bar_area_x = (x_mm + 2.5) * mm
    bar_area_w = (w_mm - 5.0) * mm
    bar_y = (y_mm + 3.2) * mm
    bar_h = (h_mm - 4.5) * mm

    # Deterministic 95-module EAN-13 bit pattern for clean crisp scanning look
    bits = "101"
    for idx, ch in enumerate(digits[:12]):
        val = (ord(ch) * (idx + 3)) % 64
        bits += format(val | 0b0100101, "07b")
        if idx == 5:
            bits += "01010"
    bits += "101"

    mod_w = bar_area_w / len(bits)
    c.setFillColor(colors.black)
    for i, b in enumerate(bits):
        if b == "1":
            c.rect(bar_area_x + i * mod_w, bar_y, mod_w * 0.92, bar_h, fill=1, stroke=0)

    c.setFont("Helvetica", 6.5)
    c.drawCentredString((x_mm + w_mm / 2.0) * mm, (y_mm + 0.9) * mm, digits)
    c.restoreState()


def _draw_veg_symbol(c: canvas.Canvas, x_mm: float, y_mm: float, size_mm: float) -> None:
    """Draw FSSAI green circle inside green square."""
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#15803d"))
    c.setLineWidth(1.1)
    c.rect(x_mm * mm, y_mm * mm, size_mm * mm, size_mm * mm, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#15803d"))
    c.circle((x_mm + size_mm / 2.0) * mm, (y_mm + size_mm / 2.0) * mm, (size_mm * 0.28) * mm, fill=1, stroke=0)
    c.restoreState()


def _draw_fssai_mark(c: canvas.Canvas, x_mm: float, y_mm: float, lic_text: str, font_pt: float, contrast: bool = True) -> None:
    c.saveState()
    if contrast:
        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.roundRect(x_mm * mm, y_mm * mm, 36 * mm, 9 * mm, 1.5 * mm, fill=1, stroke=1)
        txt_col = colors.HexColor("#0f172a")
        logo_col = colors.HexColor("#0284c7")
    else:
        txt_col = colors.HexColor("#64748b")
        logo_col = colors.HexColor("#64748b")
    c.setFillColor(logo_col)
    c.setFont("Helvetica-BoldOblique", 8.5)
    c.drawString((x_mm + 2.0) * mm, (y_mm + 5.2) * mm, "fssai")
    c.setFillColor(txt_col)
    c.setFont("Helvetica-Bold", font_pt)
    c.drawString((x_mm + 2.0) * mm, (y_mm + 1.8) * mm, lic_text)
    c.restoreState()


def generate_sample_diabcare_pdf() -> bytes:
    """Sample 1: High-risk D2C food pouch die-line (170x115mm) with multiple FSSAI & LMPC violations."""
    w_mm, h_mm = 170.0, 115.0
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w_mm * mm, h_mm * mm))

    # Background artwork panel
    c.setFillColor(colors.HexColor("#0f172a"))
    c.rect(5 * mm, 5 * mm, 160 * mm, 105 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.rect(86 * mm, 8 * mm, 76 * mm, 99 * mm, fill=1, stroke=0)

    # Front PDP (Left 78mm x 99mm)
    c.setFillColor(colors.HexColor("#38bdf8"))
    c.setFont("Helvetica-Bold", 17)
    c.drawString(12 * mm, 94 * mm, "DIABCARE")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(12 * mm, 86 * mm, "MILLET PROTEIN CRUNCH BAR")

    # Violation 1: Banned disease-cure & chemical-free claims
    c.setFillColor(colors.HexColor("#dc2626"))
    c.roundRect(12 * mm, 71 * mm, 68 * mm, 10 * mm, 1.5 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.8)
    c.drawString(14 * mm, 76.5 * mm, "Cures Diabetes Naturally!")
    c.setFont("Helvetica", 6.8)
    c.drawString(14 * mm, 72.8 * mm, "100% Chemical-Free Superfood Snack")

    # Violation 2: Undersized Veg Symbol (5.2mm vs 8mm required) placed far in bottom-right corner
    _draw_veg_symbol(c, 152, 11, 5.2)

    # Violation 3: MRP tiny 5pt (~1.27mm cap height vs 2.0mm min) + missing "Incl. of all taxes" + crowded red border (Rule 8!)
    c.setFillColor(colors.HexColor("#fef08a"))
    c.setStrokeColor(colors.HexColor("#ef4444"))
    c.setLineWidth(1.2)
    c.rect(12 * mm, 42 * mm, 24 * mm, 4.2 * mm, fill=1, stroke=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 5.0)
    c.drawString(13 * mm, 43.3 * mm, "MRP Rs.149")

    # Net Weight at 10.5pt (~2.67mm) -> skewed MRP/NetWt ratio too!
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(48 * mm, 42.5 * mm, "Net Wt: 40 g")

    # Violation 4: Invalid 13-digit FSSAI License
    _draw_fssai_mark(c, 12, 24, "Lic. No. 1001902200123", font_pt=6.0, contrast=True)

    # Back Panel Info (Right half) - missing Allergen, missing Email, missing Batch/Exp!
    c.setFillColor(colors.HexColor("#e2e8f0"))
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(90 * mm, 96 * mm, "INGREDIENTS:")
    c.setFont("Helvetica", 6.2)
    c.drawString(90 * mm, 92 * mm, "Roasted Pearl Millet (42%), Whey Protein Isolate,")
    c.drawString(90 * mm, 88.5 * mm, "Peanuts, Almond Butter, Cocoa Solids, Chicory Fiber.")

    c.setFont("Helvetica-Bold", 7.0)
    c.drawString(90 * mm, 79 * mm, "NUTRITIONAL INFORMATION (Per 100g)")
    c.setFont("Helvetica", 6.0)
    c.drawString(90 * mm, 74.5 * mm, "Energy: 412 kcal | Protein: 26g | Carbs: 38g")
    c.drawString(90 * mm, 71 * mm, "Total Sugars: 4g | Fat: 14g | Sodium: 120mg | %RDA")

    c.setFont("Helvetica-Bold", 6.5)
    c.drawString(90 * mm, 58 * mm, "Mktd By: DiabCare Nutrition Pvt Ltd, Mumbai")
    c.setFont("Helvetica", 6.0)
    c.drawString(90 * mm, 54 * mm, "Customer Care: +91-22-48901234")
    c.drawString(90 * mm, 50 * mm, "Country of Origin: India")

    _draw_ean13_bars(c, 90, 12, 36, 16, "8904123456782")
    _draw_dieline_frame(c, w_mm, h_mm)
    c.showPage()
    c.save()
    return buf.getvalue()


def generate_sample_cosmetic_pdf() -> bytes:
    """Sample 2: D2C Cosmetic Serum Outer Carton die-line (150x125mm) with CDSCO & LMPC gaps."""
    w_mm, h_mm = 150.0, 125.0
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w_mm * mm, h_mm * mm))

    c.setFillColor(colors.HexColor("#fff1f2"))
    c.rect(5 * mm, 5 * mm, 140 * mm, 115 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#ffe4e6"))
    c.rect(76 * mm, 8 * mm, 66 * mm, 109 * mm, fill=1, stroke=0)

    c.setFillColor(colors.HexColor("#881337"))
    c.setFont("Helvetica-Bold", 15)
    c.drawString(12 * mm, 102 * mm, "GLOWBOTANICS")
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(12 * mm, 94 * mm, "20% VITAMIN C + FERULIC FACE SERUM")

    # Claim violation
    c.setFillColor(colors.HexColor("#be123c"))
    c.roundRect(12 * mm, 76 * mm, 58 * mm, 12 * mm, 2 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(14 * mm, 83 * mm, "100% Chemical-Free Formula")
    c.setFont("Helvetica", 6.5)
    c.drawString(14 * mm, 78.5 * mm, "Cures Pigmentation & Acne Scars")

    # Undersized MRP & missing Incl. of all taxes
    c.setFillColor(colors.HexColor("#4c0519"))
    c.setFont("Helvetica-Bold", 5.5)
    c.drawString(12 * mm, 24 * mm, "MRP Rs.699")
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(40 * mm, 24 * mm, "Net Vol: 30 ml")

    # Back panel - missing Mfg. Lic. No., Batch No., Country of Origin, and EAN Barcode!
    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(80 * mm, 102 * mm, "INGREDIENTS:")
    c.setFont("Helvetica", 6.2)
    c.drawString(80 * mm, 97 * mm, "Aqua, 3-O-Ethyl Ascorbic Acid, Glycerin,")
    c.drawString(80 * mm, 93 * mm, "Ferulic Acid, Tocopherol, Phenoxyethanol.")

    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(80 * mm, 80 * mm, "DIRECTIONS FOR USE:")
    c.setFont("Helvetica", 6.0)
    c.drawString(80 * mm, 76 * mm, "Apply 3-4 drops on clean face every morning.")
    c.drawString(80 * mm, 64 * mm, "Exp Date: 10/2027")
    c.drawString(80 * mm, 50 * mm, "Customer Care: care@glowbotanics.in")
    c.drawString(80 * mm, 46 * mm, "Ph: +91-9820011223 | Bengaluru 560001")

    _draw_dieline_frame(c, w_mm, h_mm)
    c.showPage()
    c.save()
    return buf.getvalue()


def generate_sample_compliant_oats_pdf() -> bytes:
    """Sample 3: Benchmark compliant D2C Food Pouch die-line (210x150mm) passing all dark-store gates."""
    w_mm, h_mm = 210.0, 150.0
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w_mm * mm, h_mm * mm))

    c.setFillColor(colors.HexColor("#f8fafc"))
    c.rect(5 * mm, 5 * mm, 200 * mm, 140 * mm, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(108 * mm, 8 * mm, 94 * mm, 134 * mm, fill=1, stroke=0)

    # Front PDP with compliant Veg symbol directly beside brand/product title
    c.setFillColor(colors.HexColor("#064e3b"))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(14 * mm, 126 * mm, "PUREHARVEST")
    _draw_veg_symbol(c, 84, 123, 10.0)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(14 * mm, 114 * mm, "WHOLE GRAIN ROLLED OATS")

    # Compliant MRP (>= 3.2mm cap height, Incl of all taxes, generous Rule 8 margin)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(16 * mm, 56 * mm, "MRP Rs.349 (Incl. of all taxes)")
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(16 * mm, 38 * mm, "Net Wt: 500 g")

    # Valid 14-digit FSSAI License
    _draw_fssai_mark(c, 16, 15, "Lic. No. 10021022000485", font_pt=8.5, contrast=True)

    # Back panel with all mandatory declarations
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 8.0)
    c.drawString(114 * mm, 130 * mm, "INGREDIENTS:")
    c.setFont("Helvetica", 7.0)
    c.drawString(114 * mm, 125 * mm, "100% Whole Grain Rolled Oats.")
    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(114 * mm, 118 * mm, "ALLERGEN ADVICE: Contains Oats (Gluten).")

    c.setFont("Helvetica-Bold", 7.8)
    c.drawString(114 * mm, 106 * mm, "NUTRITIONAL INFORMATION (Per 100g & % RDA)")
    c.setFont("Helvetica", 6.8)
    c.drawString(114 * mm, 101 * mm, "Energy: 389 kcal | Protein: 13.2g | Carbs: 67.7g")
    c.drawString(114 * mm, 96.5 * mm, "Total Sugars: 0.9g | Added Sugars: 0g | Fat: 6.5g")
    c.drawString(114 * mm, 92 * mm, "Saturated Fat: 1.2g | Trans Fat: 0g | Sodium: 6mg")

    c.setFont("Helvetica-Bold", 7.0)
    c.drawString(114 * mm, 76 * mm, "Batch No.: PH-2609A  |  Mfg Date: 11/2026")
    c.drawString(114 * mm, 71 * mm, "Best Before: 12 Months from Mfg (11/2027)")
    c.setFont("Helvetica", 6.8)
    c.drawString(114 * mm, 61 * mm, "Country of Origin: India")
    c.drawString(114 * mm, 54 * mm, "Customer Care: PureHarvest Foods, Pune 411001")
    c.drawString(114 * mm, 49.5 * mm, "Tel: +91-20-67891122 | Email: care@pureharvest.in")

    _draw_ean13_bars(c, 114, 14, 44, 18, "8901234567893")
    _draw_dieline_frame(c, w_mm, h_mm)
    c.showPage()
    c.save()
    return buf.getvalue()


SAMPLES_REGISTRY = {
    "diabcare-bar": {
        "id": "diabcare-bar",
        "title": "DiabCare Millet Protein Bar (High-Risk Violations)",
        "subtitle": "170×115mm Food Pouch Die-Line • Banned cure claim, undersized MRP, corner Veg dot, 13-digit FSSAI",
        "filename": "diabcare_protein_bar_dieline.pdf",
        "category": "food",
        "geometry": "rectangular",
        "die_width_mm": 170.0,
        "die_height_mm": 115.0,
        "generator": generate_sample_diabcare_pdf,
    },
    "glowbotanics-serum": {
        "id": "glowbotanics-serum",
        "title": "GlowBotanics Vitamin C Serum (Cosmetic Violations)",
        "subtitle": "150×125mm Carton Die-Line • Chemical-free/cure claims, missing CDSCO Mfg Lic, Batch & EAN-13",
        "filename": "glowbotanics_serum_carton_dieline.pdf",
        "category": "cosmetic",
        "geometry": "rectangular",
        "die_width_mm": 150.0,
        "die_height_mm": 125.0,
        "generator": generate_sample_cosmetic_pdf,
    },
    "pureharvest-oats": {
        "id": "pureharvest-oats",
        "title": "PureHarvest Rolled Oats (Benchmark Compliant)",
        "subtitle": "210×150mm Food Pouch Die-Line • Passes FSSAI 2020, LMPC Rule 6-8 & Blinkit/Zepto Gates",
        "filename": "pureharvest_rolled_oats_compliant.pdf",
        "category": "food",
        "geometry": "rectangular",
        "die_width_mm": 210.0,
        "die_height_mm": 150.0,
        "generator": generate_sample_compliant_oats_pdf,
    },
}


@lru_cache(maxsize=8)
def get_sample_bytes(sample_id: str) -> bytes:
    if sample_id not in SAMPLES_REGISTRY:
        raise KeyError(f"Unknown sample_id '{sample_id}'")
    return SAMPLES_REGISTRY[sample_id]["generator"]()
