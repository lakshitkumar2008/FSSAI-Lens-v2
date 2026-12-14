"""End-to-end compliance audit orchestrator combining CV, PDF vectors, Gemini, and Gazette rules."""

from __future__ import annotations

import math
import uuid
from typing import Optional

from .cv_engine import (
    compute_region_contrast_ratio,
    detect_barcode_regions,
    detect_veg_nonveg_symbols,
    measure_box_distance_mm,
    measure_clear_zone,
    measure_text_region_metrology,
    norm_to_bounding_box,
    render_redline_image,
)
from .gazette_rules import (
    compute_pdp_area_cm2,
    get_gazette_thresholds,
    validate_fssai_license_number,
)
from .gemini_auditor import run_multimodal_extraction
from .models import (
    AuditCategory,
    AuditReport,
    BoundingBox,
    ComplianceViolation,
    DarkStoreGate,
    DieLineDimensions,
    ExtractedDeclarations,
    MetrologyMeasurement,
    PackageGeometry,
)
from .parsers import parse_dieline_file


def _box_from_norm(
    coords: Optional[list[float]],
    w_px: int,
    h_px: int,
    px_per_mm: float,
) -> Optional[BoundingBox]:
    if not coords or len(coords) != 4:
        return None
    ymin, xmin, ymax, xmax = [float(v) for v in coords]
    if xmax <= xmin or ymax <= ymin:
        return None
    return norm_to_bounding_box(ymin, xmin, ymax, xmax, w_px, h_px, px_per_mm)


def run_compliance_audit(
    filename: str,
    file_bytes: bytes,
    category: AuditCategory = "food",
    geometry: PackageGeometry = "rectangular",
    die_width_mm: Optional[float] = None,
    die_height_mm: Optional[float] = None,
    pdp_width_mm: Optional[float] = None,
    pdp_height_mm: Optional[float] = None,
    print_run_value_inr: int = 500000,
    api_key: Optional[str] = None,
    preferred_model: str = "gemini-2.5-flash",
    calibration_source_hint: Optional[str] = None,
) -> AuditReport:
    """Execute complete pre-press packaging die-line compliance audit."""
    audit_id = f"FL-{uuid.uuid4().hex[:8].upper()}"

    parsed = parse_dieline_file(
        filename=filename,
        data=file_bytes,
        user_width_mm=die_width_mm,
        user_height_mm=die_height_mm,
        calibration_source_hint=calibration_source_hint,
    )
    w_px, h_px = parsed.image_width_px, parsed.image_height_px
    px_mm = parsed.px_per_mm

    ext, gemini_mode, gemini_model_used = run_multimodal_extraction(
        parsed=parsed,
        category=category,
        api_key=api_key,
        preferred_model=preferred_model,
    )

    # Determine PDP physical dimensions & Statutory Gazette Tier
    pdp_box = _box_from_norm(ext.pdp_panel_box, w_px, h_px, px_mm)
    if pdp_width_mm and pdp_height_mm and pdp_width_mm > 0 and pdp_height_mm > 0:
        eff_pdp_w, eff_pdp_h = float(pdp_width_mm), float(pdp_height_mm)
    elif pdp_box and (pdp_box.w_mm * pdp_box.h_mm) >= 0.15 * (parsed.die_width_mm * parsed.die_height_mm):
        eff_pdp_w, eff_pdp_h = pdp_box.w_mm, pdp_box.h_mm
    else:
        eff_pdp_w, eff_pdp_h = parsed.die_width_mm, parsed.die_height_mm

    pdp_area_cm2 = compute_pdp_area_cm2(eff_pdp_w, eff_pdp_h, geometry=geometry)
    thresholds = get_gazette_thresholds(pdp_area_cm2)
    pdp_diag_mm = math.hypot(eff_pdp_w, eff_pdp_h)

    measurements: list[MetrologyMeasurement] = []
    violations: list[ComplianceViolation] = []
    passed_checks: list[ComplianceViolation] = []

    v_counter = 1
    p_counter = 1

    def next_vid() -> str:
        nonlocal v_counter
        vid = f"V-{v_counter:02d}"
        v_counter += 1
        return vid

    def next_pid() -> str:
        nonlocal p_counter
        pid = f"P-{p_counter:02d}"
        p_counter += 1
        return pid

    # Brand & Product anchors
    brand_box = _box_from_norm(ext.brand_logo_box, w_px, h_px, px_mm)
    product_box = _box_from_norm(ext.product_title_box, w_px, h_px, px_mm)
    anchor_box = brand_box or product_box

    if brand_box:
        measurements.append(
            MetrologyMeasurement(
                element_type="brand_logo",
                label="Brand / Logo Anchor",
                box=brand_box,
                measurement_source="gemini_vision" if gemini_mode == "gemini_multimodal" else "pdf_vector",
                extracted_text=ext.brand_name,
            )
        )
    if product_box:
        measurements.append(
            MetrologyMeasurement(
                element_type="product_title",
                label="Product Name Anchor",
                box=product_box,
                measurement_source="gemini_vision" if gemini_mode == "gemini_multimodal" else "pdf_vector",
                extracted_text=ext.product_name,
            )
        )

    # 1. VEG / NON-VEG SYMBOL CHECK (FOOD)
    if category == "food":
        gem_veg_box = _box_from_norm(ext.veg_non_veg_box, w_px, h_px, px_mm)
        cv_veg_cands = detect_veg_nonveg_symbols(parsed, hint_box=gem_veg_box)

        if cv_veg_cands:
            top_sym = cv_veg_cands[0]
            veg_box = top_sym["box"]
            sym_type = top_sym["symbol_type"]
            outer_mm = top_sym["outer_side_mm"]
            inner_mm = top_sym["inner_size_mm"]
            contrast = top_sym["contrast_ratio"]
            src = "hybrid" if gem_veg_box else "opencv_cv"
        elif gem_veg_box and ext.veg_non_veg_type not in ("missing", "not_applicable"):
            veg_box = gem_veg_box
            sym_type = ext.veg_non_veg_type
            outer_mm = round(min(veg_box.w_mm, veg_box.h_mm), 2)
            inner_mm = round(outer_mm * 0.5, 2)
            contrast = compute_region_contrast_ratio(parsed.image_bgr, veg_box)
            src = "gemini_vision"
        else:
            veg_box = None
            sym_type = "missing"
            outer_mm = 0.0
            inner_mm = 0.0
            contrast = 0.0
            src = "opencv_cv"

        if veg_box is None or sym_type == "missing":
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="FSSAI-SCH2-VEG-MISSING",
                    title="Missing Veg / Non-Veg Symbol on Principal Display Panel",
                    severity="critical",
                    regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                    gazette_clause="Regulation 5(4)(b) & Schedule II",
                    box=None,
                    measured_value="Not detected",
                    required_value=f"{thresholds.veg_symbol_square_mm:.1f}mm square ({thresholds.veg_symbol_inner_mm:.1f}mm dot/triangle)",
                    delta_summary="Missing mandatory dietary symbol",
                    dark_store_impact=["Blinkit Instant Delisting", "Zepto GRN Rejection", "FSSAI Sec. 52 Misbranding Penalty"],
                    remediation=f"Place a compliant {thresholds.veg_symbol_square_mm:.1f}mm x {thresholds.veg_symbol_square_mm:.1f}mm Veg (green circle) or Non-Veg (brown triangle) symbol immediately beside the brand/product name on the PDP.",
                    measurement_callout="Missing Veg/Non-Veg Symbol",
                )
            )
        else:
            dist_brand = measure_box_distance_mm(veg_box, anchor_box) if anchor_box else None
            if brand_box and product_box:
                dist_brand = min(
                    measure_box_distance_mm(veg_box, brand_box),
                    measure_box_distance_mm(veg_box, product_box),
                )
            max_prox_mm = round(max(22.0, min(32.0, pdp_diag_mm * 0.16)), 1)
            prox_ok = dist_brand is None or dist_brand <= max_prox_mm
            size_ok = outer_mm >= thresholds.veg_symbol_square_mm * 0.92
            shape_ok = sym_type != "non_veg_legacy_circle"

            measurements.append(
                MetrologyMeasurement(
                    element_type="non_veg_symbol" if "non_veg" in sym_type else "veg_symbol",
                    label=f"Dietary Symbol ({sym_type})",
                    box=veg_box,
                    measured_height_mm=outer_mm,
                    required_min_height_mm=thresholds.veg_symbol_square_mm,
                    distance_to_brand_mm=dist_brand,
                    contrast_ratio=contrast,
                    measurement_source=src,
                    is_compliant=(size_ok and prox_ok and shape_ok),
                )
            )

            if not shape_ok:
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-2020-NONVEG-TRIANGLE",
                        title="Outdated Brown Circle Used Instead of Mandatory Brown Triangle",
                        severity="critical",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(4)(b) — 2020 Non-Veg Symbol Amendment",
                        box=veg_box,
                        measured_value="Brown filled circle",
                        required_value="Brown filled triangle inside brown square",
                        delta_summary="Legacy symbol invalid post-2020 Gazette",
                        dark_store_impact=["Blinkit Compliance Delisting", "Amazon India Suppression", "FSSAI Adjudication Fine"],
                        remediation="Replace the legacy brown circle inside the square with a brown filled equilateral triangle per FSSAI 2020 Regulations.",
                        measurement_callout="Legacy Circle (Needs Triangle)",
                    )
                )

            if not size_ok:
                delta_mm = round(outer_mm - thresholds.veg_symbol_square_mm, 2)
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-SCH2-VEG-SIZE",
                        title="Veg / Non-Veg Symbol Undersized for PDP Area Tier",
                        severity="critical",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause=f"Schedule II Table 1 ({thresholds.pdp_tier_label})",
                        box=veg_box,
                        measured_value=f"{outer_mm:.1f}mm square ({inner_mm:.1f}mm inner)",
                        required_value=f">= {thresholds.veg_symbol_square_mm:.1f}mm square (>= {thresholds.veg_symbol_inner_mm:.1f}mm inner)",
                        delta_summary=f"{delta_mm:.1f}mm below Schedule II minimum",
                        dark_store_impact=["Zepto QA Hold", "Blinkit Audit Rejection", "₹3 Lakh FSSAI Misbranding Risk"],
                        remediation=f"Scale the outer square to at least {thresholds.veg_symbol_square_mm:.1f}mm x {thresholds.veg_symbol_square_mm:.1f}mm with inner shape >= {thresholds.veg_symbol_inner_mm:.1f}mm.",
                        measurement_callout=f"Veg {outer_mm:.1f}mm < {thresholds.veg_symbol_square_mm:.1f}mm",
                    )
                )

            if not prox_ok and dist_brand is not None:
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-R5-VEG-PROXIMITY",
                        title="Veg / Non-Veg Symbol Not Adjacent to Brand / Product Name",
                        severity="high",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(4)(b) — 'Just close in proximity to name/brand name'",
                        box=veg_box,
                        measured_value=f"{dist_brand:.1f}mm edge gap from Brand/Product",
                        required_value=f"<= {max_prox_mm:.1f}mm (adjacent to Brand/Product title)",
                        delta_summary=f"+{dist_brand - max_prox_mm:.1f}mm outside proximity envelope",
                        dark_store_impact=["Blinkit Dark-Store QA Flag", "FSSAI Inspection Notice"],
                        remediation="Relocate the Veg/Non-Veg symbol directly beside or immediately above the primary Brand Logo or Product Name on the PDP.",
                        measurement_callout=f"Symbol Gap {dist_brand:.1f}mm (Too Far)",
                    )
                )

            if shape_ok and size_ok and prox_ok:
                passed_checks.append(
                    ComplianceViolation(
                        id=next_pid(),
                        code="FSSAI-SCH2-VEG-PASS",
                        title="Veg / Non-Veg Symbol Dimensions & Brand Proximity Compliant",
                        severity="pass",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(4)(b) & Schedule II",
                        box=veg_box,
                        measured_value=f"{outer_mm:.1f}mm sq, {dist_brand or 0:.1f}mm gap",
                        required_value=f">= {thresholds.veg_symbol_square_mm:.1f}mm sq",
                        delta_summary="Meets statutory dimensions & proximity",
                        remediation="No change needed.",
                        measurement_callout="Veg Symbol OK",
                    )
                )

    # 2. MRP NUMERAL FONT HEIGHT, WIDTH RATIO, CLEAR-ZONE & TAX TEXT
    mrp_box = _box_from_norm(ext.mrp_box, w_px, h_px, px_mm)
    mrp_num_box = _box_from_norm(ext.mrp_numerals_only_box, w_px, h_px, px_mm) or mrp_box
    mrp_height_mm: Optional[float] = None

    if not mrp_box and not ext.mrp_text:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="LMPC-R6-MRP-MISSING",
                title="Missing Mandatory Maximum Retail Price (MRP) Declaration",
                severity="critical",
                regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                gazette_clause="Rule 6(1)(e)",
                box=None,
                measured_value="Not detected",
                required_value=f"MRP >= {thresholds.lmpc_min_font_mm:.1f}mm + 'Incl. of all taxes'",
                delta_summary="Mandatory statutory declaration absent",
                dark_store_impact=["Blinkit/Zepto Hard GRN Block", "Legal Metrology Seizure & ₹25,000+ Fine"],
                remediation=f"Add 'MRP ₹XX.XX (Incl. of all taxes)' with numerals >= {thresholds.lmpc_min_font_mm:.1f}mm height and Rule 8 clear margins.",
                measurement_callout="Missing MRP Declaration",
            )
        )
    else:
        target_box = mrp_num_box or mrp_box
        assert target_box is not None
        mrp_height_mm, mrp_wh_ratio, mrp_src = measure_text_region_metrology(parsed, target_box, r"\d")
        mrp_clear = measure_clear_zone(parsed, mrp_box or target_box, mrp_height_mm or thresholds.lmpc_min_font_mm)
        mrp_ok = mrp_height_mm is None or mrp_height_mm >= thresholds.lmpc_min_font_mm * 0.92

        measurements.append(
            MetrologyMeasurement(
                element_type="mrp_numerals",
                label="MRP Numeral Metrology",
                box=mrp_box or target_box,
                measured_height_mm=mrp_height_mm,
                required_min_height_mm=thresholds.lmpc_min_font_mm,
                width_to_height_ratio=mrp_wh_ratio,
                clear_zone=mrp_clear,
                measurement_source=mrp_src,  # type: ignore[arg-type]
                extracted_text=ext.mrp_text,
                is_compliant=mrp_ok and mrp_clear.is_compliant and ext.mrp_has_incl_taxes,
            )
        )

        if mrp_height_mm is not None and not mrp_ok:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R7-MRP-FONT",
                    title="MRP Numeral Height Below Legal Metrology PDP Minimum",
                    severity="critical",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause=f"Rule 7 & Table I ({thresholds.pdp_tier_label})",
                    box=mrp_box or target_box,
                    measured_value=f"{mrp_height_mm:.2f}mm numeral height",
                    required_value=f">= {thresholds.lmpc_min_font_mm:.1f}mm",
                    delta_summary=f"{mrp_height_mm - thresholds.lmpc_min_font_mm:.2f}mm undersized",
                    dark_store_impact=["Legal Metrology ₹25,000–₹1,00,000 Fine", "Blinkit/Zepto Catalogue Block"],
                    remediation=f"Increase MRP price numeral cap height from {mrp_height_mm:.2f}mm to >= {thresholds.lmpc_min_font_mm:.1f}mm.",
                    measurement_callout=f"MRP {mrp_height_mm:.1f}mm < {thresholds.lmpc_min_font_mm:.1f}mm",
                )
            )

        if mrp_wh_ratio is not None and mrp_wh_ratio < 0.333:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R7-WIDTH-RATIO",
                    title="MRP Numerals Violate Minimum 1:3 Width-to-Height Proportion",
                    severity="high",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 7(2) — Numeral Width >= 1/3 Height",
                    box=mrp_box or target_box,
                    measured_value=f"{mrp_wh_ratio:.2f} width/height ratio",
                    required_value=">= 0.33 (1/3 of height)",
                    delta_summary="Condensed font fails Rule 7(2)",
                    dark_store_impact=["Legal Metrology Inspection Objection"],
                    remediation="Use a wider typeface or remove horizontal condensing so numeral width is at least 1/3 of height.",
                    measurement_callout=f"MRP Ratio {mrp_wh_ratio:.2f} < 0.33",
                )
            )

        if not mrp_clear.is_compliant:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R8-MRP-CLEARZONE",
                    title="MRP Violates Rule 8 Surrounding Free-Space Clear Zone",
                    severity="high",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 8 — 1H Top/Bottom & 2H Left/Right Clear Space",
                    box=mrp_box or target_box,
                    measured_value=f"T:{mrp_clear.top_mm:.1f} B:{mrp_clear.bottom_mm:.1f} L:{mrp_clear.left_mm:.1f} R:{mrp_clear.right_mm:.1f}mm",
                    required_value=f"T/B >= {mrp_clear.required_vertical_mm:.1f}mm, L/R >= {mrp_clear.required_horizontal_mm:.1f}mm",
                    delta_summary="Graphics/border encroach on MRP clear space",
                    dark_store_impact=["Legal Metrology Rule 8 Citation", "Pre-Press Rework Required"],
                    remediation=f"Expand blank background margin around MRP box to >= {mrp_clear.required_vertical_mm:.1f}mm top/bottom and >= {mrp_clear.required_horizontal_mm:.1f}mm left/right.",
                    measurement_callout="MRP Clear-Zone Violation",
                )
            )

        if not ext.mrp_has_incl_taxes:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R6-MRP-TAX-TEXT",
                    title="MRP Missing Mandatory 'Inclusive of all taxes' Qualifier",
                    severity="high",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 2(m) & Rule 6(1)(e)",
                    box=mrp_box or target_box,
                    measured_value=ext.mrp_text or "MRP text missing tax phrase",
                    required_value="'MRP ₹... (Incl. of all taxes)'",
                    delta_summary="Missing statutory tax inclusion phrase",
                    dark_store_impact=["Amazon India Pricing Rejection", "LMPC Rule 6 Non-Compliance"],
                    remediation="Append '(Incl. of all taxes)' or 'Inclusive of all taxes' right next to the MRP figure.",
                    measurement_callout="Missing 'Incl. of all taxes'",
                )
            )

        if mrp_ok and mrp_clear.is_compliant and ext.mrp_has_incl_taxes:
            passed_checks.append(
                ComplianceViolation(
                    id=next_pid(),
                    code="LMPC-MRP-PASS",
                    title="MRP Font Height, Tax Phrase & Clear-Zone Compliant",
                    severity="pass",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 6, 7 & 8",
                    box=mrp_box or target_box,
                    measured_value=f"{mrp_height_mm or 0:.2f}mm height",
                    required_value=f">= {thresholds.lmpc_min_font_mm:.1f}mm",
                    delta_summary="Compliant",
                    remediation="No change needed.",
                    measurement_callout="MRP OK",
                )
            )

    # 3. NET WEIGHT / QUANTITY NUMERAL HEIGHT, CLEAR-ZONE & MRP-TO-NET-QTY RATIO
    net_box = _box_from_norm(ext.net_weight_box, w_px, h_px, px_mm)
    net_num_box = _box_from_norm(ext.net_weight_numerals_only_box, w_px, h_px, px_mm) or net_box
    net_height_mm: Optional[float] = None

    if not net_box and not ext.net_weight_text:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="LMPC-R6-NETQTY-MISSING",
                title="Missing Mandatory Net Quantity / Weight Declaration",
                severity="critical",
                regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                gazette_clause="Rule 6(1)(c) & Rule 12",
                box=None,
                measured_value="Not detected",
                required_value=f"Metric Net Qty >= {thresholds.lmpc_min_font_mm:.1f}mm",
                delta_summary="Mandatory Net Weight/Volume missing",
                dark_store_impact=["Blinkit/Zepto/Amazon Catalog Rejection", "LMPC Seizure"],
                remediation=f"Declare Net Quantity in standard metric units (g/kg/ml/L) with numeral height >= {thresholds.lmpc_min_font_mm:.1f}mm.",
                measurement_callout="Missing Net Quantity",
            )
        )
    else:
        n_target = net_num_box or net_box
        assert n_target is not None
        net_height_mm, net_wh_ratio, net_src = measure_text_region_metrology(parsed, n_target, r"\d")
        net_clear = measure_clear_zone(parsed, net_box or n_target, net_height_mm or thresholds.lmpc_min_font_mm)
        net_ok = net_height_mm is None or net_height_mm >= thresholds.lmpc_min_font_mm * 0.92

        measurements.append(
            MetrologyMeasurement(
                element_type="net_weight_numerals",
                label="Net Weight Numeral Metrology",
                box=net_box or n_target,
                measured_height_mm=net_height_mm,
                required_min_height_mm=thresholds.lmpc_min_font_mm,
                width_to_height_ratio=net_wh_ratio,
                clear_zone=net_clear,
                measurement_source=net_src,  # type: ignore[arg-type]
                extracted_text=ext.net_weight_text,
                is_compliant=net_ok and net_clear.is_compliant,
            )
        )

        if net_height_mm is not None and not net_ok:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R7-NETQTY-FONT",
                    title="Net Weight Numeral Height Below Legal Metrology Table I Minimum",
                    severity="critical",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause=f"Rule 7 & Table I ({thresholds.pdp_tier_label})",
                    box=net_box or n_target,
                    measured_value=f"{net_height_mm:.2f}mm numeral height",
                    required_value=f">= {thresholds.lmpc_min_font_mm:.1f}mm",
                    delta_summary=f"{net_height_mm - thresholds.lmpc_min_font_mm:.2f}mm undersized",
                    dark_store_impact=["Legal Metrology Penalty", "Blinkit Catalog Hold"],
                    remediation=f"Increase Net Weight numeral height to >= {thresholds.lmpc_min_font_mm:.1f}mm on the PDP.",
                    measurement_callout=f"Net Wt {net_height_mm:.1f}mm < {thresholds.lmpc_min_font_mm:.1f}mm",
                )
            )
        elif net_height_mm is not None and mrp_height_mm is not None:
            ratio_mrp_net = round(mrp_height_mm / max(net_height_mm, 0.1), 2)
            if ratio_mrp_net < 0.6 or ratio_mrp_net > 2.2:
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="LMPC-MRP-NET-RATIO",
                        title="Disproportionate MRP vs. Net Weight Font Height Ratio",
                        severity="warning",
                        regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                        gazette_clause="Rule 7 — Equal Statutory Prominence on PDP",
                        box=mrp_box or n_target,
                        measured_value=f"MRP {mrp_height_mm:.2f}mm vs Net Wt {net_height_mm:.2f}mm (Ratio {ratio_mrp_net:.2f}x)",
                        required_value="Balanced statutory prominence (0.75x–1.5x) & both >= Table I min",
                        delta_summary=f"Ratio {ratio_mrp_net:.2f}x skewed",
                        dark_store_impact=["Pre-Press Legibility Risk"],
                        remediation="Harmonize MRP and Net Weight numeral heights so neither declaration is visually dwarfed on the die-line.",
                        measurement_callout=f"MRP/Net Ratio {ratio_mrp_net:.2f}x",
                    )
                )

        if not net_clear.is_compliant:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="LMPC-R8-NETQTY-CLEARZONE",
                    title="Net Weight Violates Rule 8 Clear-Space Margin",
                    severity="warning",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 8 — Surrounding Free Space",
                    box=net_box or n_target,
                    measured_value=f"T:{net_clear.top_mm:.1f} B:{net_clear.bottom_mm:.1f} L:{net_clear.left_mm:.1f} R:{net_clear.right_mm:.1f}mm",
                    required_value=f"T/B >= {net_clear.required_vertical_mm:.1f}mm, L/R >= {net_clear.required_horizontal_mm:.1f}mm",
                    delta_summary="Graphic/text crowding around Net Weight",
                    dark_store_impact=["LMPC Audit Remark"],
                    remediation="Clear surrounding ink/artwork around Net Quantity to satisfy Rule 8 margins.",
                    measurement_callout="Net Wt Clear-Zone Crowded",
                )
            )
        elif net_ok:
            passed_checks.append(
                ComplianceViolation(
                    id=next_pid(),
                    code="LMPC-NETQTY-PASS",
                    title="Net Weight Numeral Height & Clear-Zone Compliant",
                    severity="pass",
                    regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                    gazette_clause="Rule 6, 7 & 8",
                    box=net_box or n_target,
                    measured_value=f"{net_height_mm or 0:.2f}mm height",
                    required_value=f">= {thresholds.lmpc_min_font_mm:.1f}mm",
                    delta_summary="Compliant",
                    remediation="No change needed.",
                    measurement_callout="Net Wt OK",
                )
            )

    # 4. FSSAI LICENSE (FOOD) OR CDSCO MFG LICENSE (COSMETIC)
    fssai_valid_fmt: Optional[bool] = None
    if category == "food":
        fssai_box = _box_from_norm(ext.fssai_box, w_px, h_px, px_mm)
        fssai_num_box = _box_from_norm(ext.fssai_numerals_box, w_px, h_px, px_mm) or fssai_box
        fssai_valid_fmt, fssai_msg = validate_fssai_license_number(ext.fssai_license_text)

        if not ext.fssai_license_text and not fssai_box:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="FSSAI-R5-LIC-MISSING",
                    title="Missing FSSAI Logo & 14-Digit License Number",
                    severity="critical",
                    regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                    gazette_clause="Regulation 5(3)(c) — Mandatory FSSAI Logo & 14-Digit Lic. No.",
                    box=None,
                    measured_value="Not detected",
                    required_value="FSSAI Logo + 14-digit Lic. No. in contrasting color",
                    delta_summary="Missing statutory license",
                    dark_store_impact=["Blinkit/Zepto/Amazon Onboarding Blocked", "Unlicensed Food Seizure"],
                    remediation="Add the official FSSAI graphic logo paired with your valid 14-digit 'Lic. No. XXXXXXXXXXXXXX'.",
                    measurement_callout="Missing FSSAI License",
                )
            )
        else:
            f_h_mm: Optional[float] = None
            f_contrast: Optional[float] = None
            if fssai_num_box:
                f_h_mm, _, f_src = measure_text_region_metrology(parsed, fssai_num_box, r"\d")
                f_contrast = compute_region_contrast_ratio(parsed.image_bgr, fssai_num_box)
                measurements.append(
                    MetrologyMeasurement(
                        element_type="fssai_license",
                        label="FSSAI License Number",
                        box=fssai_box or fssai_num_box,
                        measured_height_mm=f_h_mm,
                        required_min_height_mm=thresholds.fssai_min_font_mm,
                        contrast_ratio=f_contrast,
                        measurement_source=f_src,  # type: ignore[arg-type]
                        extracted_text=ext.fssai_license_text,
                        is_compliant=bool(fssai_valid_fmt),
                    )
                )

            if not fssai_valid_fmt:
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-R5-LIC-INVALID",
                        title="Invalid FSSAI License Numeral Count / Structure",
                        severity="critical",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(3)(c) — 14-Digit FoSCoS License Format",
                        box=fssai_box or fssai_num_box,
                        measured_value=ext.fssai_license_text or "Invalid",
                        required_value="Exactly 14 numeric digits starting with 1 or 2",
                        delta_summary=fssai_msg,
                        dark_store_impact=["FoSCoS Portal Validation Fail", "Blinkit/Zepto Instant Rejection"],
                        remediation="Verify and correct the 14-digit FSSAI license number from your FoSCoS certificate before printing.",
                        measurement_callout="Invalid FSSAI Lic. No.",
                    )
                )
            if f_h_mm is not None and f_h_mm < max(1.0, thresholds.fssai_min_font_mm * 0.6):
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-R6-LIC-SIZE",
                        title="FSSAI License Numerals Below PDP Readability Threshold",
                        severity="high",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 6(3) Table 1",
                        box=fssai_box or fssai_num_box,
                        measured_value=f"{f_h_mm:.2f}mm",
                        required_value=f">= {thresholds.fssai_min_font_mm:.1f}mm (PDP tier)",
                        delta_summary=f"{f_h_mm - thresholds.fssai_min_font_mm:.2f}mm below PDP minimum",
                        dark_store_impact=["QA Optical Scan Failure"],
                        remediation=f"Enlarge FSSAI license numerals to >= {thresholds.fssai_min_font_mm:.1f}mm.",
                        measurement_callout=f"Lic. {f_h_mm:.1f}mm < {thresholds.fssai_min_font_mm:.1f}mm",
                    )
                )
            if f_contrast is not None and f_contrast < 2.5:
                violations.append(
                    ComplianceViolation(
                        id=next_vid(),
                        code="FSSAI-R5-LIC-CONTRAST",
                        title="Low Contrast on FSSAI License / Logo Background",
                        severity="warning",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(3) — Contrasting Color Requirement",
                        box=fssai_box or fssai_num_box,
                        measured_value=f"{f_contrast:.2f}:1 contrast",
                        required_value=">= 3.0:1 sharp contrast",
                        delta_summary="Insufficient background contrast",
                        dark_store_impact=["Print Legibility Issue"],
                        remediation="Place the FSSAI logo and 14-digit license number inside a solid high-contrast white/dark pill.",
                        measurement_callout=f"Low Contrast ({f_contrast:.1f}:1)",
                    )
                )
            if fssai_valid_fmt and (f_h_mm is None or f_h_mm >= max(1.0, thresholds.fssai_min_font_mm * 0.6)):
                passed_checks.append(
                    ComplianceViolation(
                        id=next_pid(),
                        code="FSSAI-LIC-PASS",
                        title="14-Digit FSSAI License Number & Proportions Valid",
                        severity="pass",
                        regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                        gazette_clause="Regulation 5(3)(c)",
                        box=fssai_box or fssai_num_box,
                        measured_value=ext.fssai_license_text or "14 digits",
                        required_value="14-digit FoSCoS Lic. No.",
                        delta_summary="Valid 14-digit format",
                        remediation="No change needed.",
                        measurement_callout="FSSAI Lic OK",
                    )
                )
    else:
        cos_box = _box_from_norm(ext.cosmetic_mfg_license_box, w_px, h_px, px_mm)
        if not ext.cosmetic_mfg_license_text:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="CDSCO-R34-MFGLIC-MISSING",
                    title="Missing Cosmetic Manufacturing License Number (Mfg. Lic. No.)",
                    severity="critical",
                    regulation_act="Cosmetics Rules, 2020 (CDSCO)",
                    gazette_clause="Rule 34(4) — Inner & Outer Label Disclosures",
                    box=None,
                    measured_value="Not detected",
                    required_value="Valid State/CDSCO Mfg. Lic. No. (or RC No. for imports)",
                    delta_summary="Missing statutory cosmetic license",
                    dark_store_impact=["Blinkit/Zepto/Nykaa/Amazon Delisting", "Drugs & Cosmetics Act Prosecution"],
                    remediation="Print the exact Manufacturing License Number (e.g., 'Mfg. Lic. No.: COS/XX/XXXX') on the outer carton and inner container.",
                    measurement_callout="Missing Mfg. Lic. No.",
                )
            )
        else:
            passed_checks.append(
                ComplianceViolation(
                    id=next_pid(),
                    code="CDSCO-MFGLIC-PASS",
                    title="Cosmetic Manufacturing License Declared",
                    severity="pass",
                    regulation_act="Cosmetics Rules, 2020 (CDSCO)",
                    gazette_clause="Rule 34(4)",
                    box=cos_box,
                    measured_value=ext.cosmetic_mfg_license_text,
                    required_value="Mfg. Lic. No.",
                    delta_summary="Present",
                    remediation="No change needed.",
                    measurement_callout="Mfg Lic OK",
                )
            )

    # 5. BANNED & RESTRICTED HEALTH / MARKETING CLAIMS
    for claim in ext.detected_claims:
        c_box = _box_from_norm(claim.box, w_px, h_px, px_mm)
        sev = "critical" if claim.severity == "critical" else "high"
        if c_box:
            measurements.append(
                MetrologyMeasurement(
                    element_type="health_claim",
                    label=f"Claim: {claim.phrase}",
                    box=c_box,
                    measurement_source="gemini_vision" if gemini_mode == "gemini_multimodal" else "pdf_vector",
                    extracted_text=claim.phrase,
                    is_compliant=False,
                )
            )
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="FSSAI-AC-R10-CLAIM" if sev == "critical" else "FSSAI-AC-SCH5-CLAIM",
                title=claim.reason or f"Prohibited / Restricted Claim: '{claim.phrase}'",
                severity=sev,  # type: ignore[arg-type]
                regulation_act="FSSAI (Advertising & Claims) Reg. 2018 / Consumer Protection Act",
                gazette_clause=claim.gazette_rule or "Regulation 10 / Schedule V",
                box=c_box,
                measured_value=f"\"{claim.phrase}\"",
                required_value="Zero disease-cure or unsubstantiated '100% chemical-free/pure' claims",
                delta_summary="Instant statutory & marketplace violation",
                dark_store_impact=["₹10 Lakh FSS Act Sec. 53 Penalty", "Instant Blinkit/Zepto/Amazon Takedown"],
                remediation=f"Remove '{claim.phrase}' from the packaging artwork before plate/cylinder engraving.",
                measurement_callout=f"Banned: {claim.phrase[:20]}",
            )
        )

    # 6. BATCH NO., MFG/EXP DATES, CONSUMER CARE, ORIGIN, INGREDIENTS, NUTRITION, ALLERGENS, BARCODE
    if not ext.batch_no or not ext.exp_date:
        batch_box = _box_from_norm(ext.batch_dates_box, w_px, h_px, px_mm)
        missing_parts = []
        if not ext.batch_no:
            missing_parts.append("Batch No.")
        if not ext.mfg_date:
            missing_parts.append("Mfg Date")
        if not ext.exp_date:
            missing_parts.append("Expiry / Best Before Date")
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="LMPC-BATCH-EXP-MISSING",
                title=f"Incomplete Batch / Date Coding ({', '.join(missing_parts)})",
                severity="critical" if not ext.batch_no or not ext.exp_date else "warning",
                regulation_act="FSSAI L&D Reg. 2020 / Cosmetics Rules 2020 / LMPC 2011",
                gazette_clause="Reg. 5(3) / Rule 34 / Dark-Store Shelf-Life SLA",
                box=batch_box,
                measured_value=f"Batch={ext.batch_no or 'None'}, Mfg={ext.mfg_date or 'None'}, Exp={ext.exp_date or 'None'}",
                required_value="Batch/Lot No. + Mfg/PKD + Expiry/Best Before",
                delta_summary=f"Missing: {', '.join(missing_parts)}",
                dark_store_impact=["Blinkit/Zepto 60% Shelf-Life GRN Reject", "Traceability Non-Compliance"],
                remediation="Ensure dedicated coding window or pre-printed Batch No., Mfg Date, and Use-By/Best-Before declarations are present.",
                measurement_callout=f"Missing {'/'.join(missing_parts[:2])}",
            )
        )

    care_box = _box_from_norm(ext.customer_care_box, w_px, h_px, px_mm)
    if not ext.customer_care_text or not ext.customer_care_has_phone_and_email:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="LMPC-R6-CARE-INCOMPLETE",
                title="Consumer Care Details Missing Mandatory Phone or Email",
                severity="high",
                regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                gazette_clause="Rule 6(2) — Consumer Care Name, Address, Phone & Email",
                box=care_box,
                measured_value=ext.customer_care_text or "Not detected",
                required_value="Customer Care Name/Address + Telephone + Email ID",
                delta_summary="Missing complete Rule 6(2) contact info",
                dark_store_impact=["Amazon/Blinkit Listing Hold", "LMPC Compounding Fine"],
                remediation="Include complete Consumer Care Officer/Cell address, active toll-free/phone number, AND email address.",
                measurement_callout="Incomplete Consumer Care",
            )
        )

    origin_box = _box_from_norm(ext.country_of_origin_box, w_px, h_px, px_mm)
    if not ext.country_of_origin:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="LMPC-R6-ORIGIN-MISSING",
                title="Missing 'Country of Origin' Declaration",
                severity="high",
                regulation_act="Legal Metrology (Packaged Commodities) Rules, 2011",
                gazette_clause="Rule 6(10) & E-Commerce Parity Mandate",
                box=origin_box,
                measured_value="Not detected",
                required_value="'Country of Origin: India' (or country of manufacture)",
                delta_summary="Mandatory for Amazon/Blinkit/Zepto catalogs",
                dark_store_impact=["Amazon India/Blinkit Listing Suppression"],
                remediation="Add 'Country of Origin: India' (or actual origin) clearly on the pack.",
                measurement_callout="Missing Country of Origin",
            )
        )

    if not ext.ingredients_present:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="REG-INGREDIENTS-MISSING",
                title="Missing Descending Ingredients / INCI Declaration",
                severity="critical",
                regulation_act="FSSAI L&D Reg. 2020 (Reg. 5(2)) / Cosmetics Rules 2020 (Rule 34)",
                gazette_clause="Descending Order by Weight/Volume",
                box=None,
                measured_value="Not detected",
                required_value="'INGREDIENTS:' header with full descending list",
                delta_summary="Mandatory compositional disclosure missing",
                dark_store_impact=["Immediate Regulatory & Dark-Store Delisting"],
                remediation="Add the complete list of ingredients in descending order of proportion preceded by 'INGREDIENTS:'.",
                measurement_callout="Missing Ingredients List",
            )
        )

    if category == "food":
        if not ext.nutrition_table_present:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="FSSAI-R5-NUTRITION-MISSING",
                    title="Missing Nutritional Information Table (Per 100g & % RDA)",
                    severity="high",
                    regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                    gazette_clause="Regulation 5(3)(b) — Energy, Protein, Carbs, Sugars, Fats, Sodium, % RDA",
                    box=None,
                    measured_value="Not detected",
                    required_value="Nutrition table per 100g/100ml + per serve % RDA",
                    delta_summary="Missing mandatory nutrition facts",
                    dark_store_impact=["Blinkit/Zepto Food Onboarding Fail"],
                    remediation="Include the FSSAI 2020 Nutritional Information panel with Energy, Protein, Carbohydrate, Total/Added Sugars, Total/Saturated/Trans Fat, Sodium, and % RDA.",
                    measurement_callout="Missing Nutrition Facts",
                )
            )
        if not ext.allergen_declaration_present:
            violations.append(
                ComplianceViolation(
                    id=next_vid(),
                    code="FSSAI-R5-ALLERGEN-MISSING",
                    title="Missing Mandatory Allergen Declaration ('Contains...')",
                    severity="high",
                    regulation_act="FSSAI (Labelling & Display) Regulations, 2020",
                    gazette_clause="Regulation 5(10) — Bold 'Contains:' Allergen Warning",
                    box=None,
                    measured_value="Not detected",
                    required_value="Separate 'Allergen Advice / Contains:' statement",
                    delta_summary="Missing allergen disclosure",
                    dark_store_impact=["Critical Consumer Safety Liability", "Blinkit QA Rejection"],
                    remediation="Add a clearly highlighted 'ALLERGEN ADVICE: Contains ...' (or 'Manufactured in a facility that processes nuts/dairy/soy/gluten') line below Ingredients.",
                    measurement_callout="Missing Allergen Info",
                )
            )

    # 7. DARK-STORE GS1 EAN-13 BARCODE CHECK
    gem_bc_box = _box_from_norm(ext.barcode_box, w_px, h_px, px_mm)
    cv_bc_boxes = detect_barcode_regions(parsed)
    bc_box = gem_bc_box or (cv_bc_boxes[0] if cv_bc_boxes else None)

    if not ext.barcode_detected and bc_box is None:
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="DARKSTORE-EAN13-MISSING",
                title="Missing GS1 EAN-13 / UPC Dark-Store Intake Barcode",
                severity="high",
                regulation_act="Quick-Commerce Dark-Store & GS1 Supply Chain Standard",
                gazette_clause="Blinkit / Zepto / Amazon FBA Automated GRN Requirement",
                box=None,
                measured_value="No 1D barcode detected",
                required_value="Scannable GS1 EAN-13 barcode with white quiet zone",
                delta_summary="Warehouse scanner cannot ingest SKU",
                dark_store_impact=["Blinkit Dark-Store Gate Rejection", "Zepto Warehouse RTV"],
                remediation="Reserve a minimum 26mm x 14mm high-contrast white quiet zone for a valid GS1 India EAN-13 barcode.",
                measurement_callout="Missing EAN-13 Barcode",
            )
        )
    elif bc_box:
        measurements.append(
            MetrologyMeasurement(
                element_type="barcode",
                label="GS1 EAN-13 Barcode",
                box=bc_box,
                contrast_ratio=compute_region_contrast_ratio(parsed.image_bgr, bc_box),
                measurement_source="hybrid" if (gem_bc_box and cv_bc_boxes) else ("opencv_cv" if cv_bc_boxes else "gemini_vision"),
                extracted_text=ext.barcode_value,
                is_compliant=True,
            )
        )
        passed_checks.append(
            ComplianceViolation(
                id=next_pid(),
                code="DARKSTORE-EAN13-PASS",
                title="GS1 EAN-13 Barcode Region Detected for Dark-Store Scanning",
                severity="pass",
                regulation_act="Quick-Commerce Dark-Store & GS1 Supply Chain Standard",
                gazette_clause="Blinkit / Zepto / Amazon GRN",
                box=bc_box,
                measured_value=ext.barcode_value or f"{bc_box.w_mm:.1f}x{bc_box.h_mm:.1f}mm",
                required_value="Scannable EAN-13",
                delta_summary="Detected",
                remediation="No change needed.",
                measurement_callout="Barcode OK",
            )
        )

    # 8. ADDITIONAL GEMINI VISUAL OBSERVATIONS
    for obs in ext.additional_visual_observations:
        o_box = _box_from_norm(obs.box, w_px, h_px, px_mm)
        sev = obs.severity if obs.severity in ("critical", "high", "warning") else "warning"
        violations.append(
            ComplianceViolation(
                id=next_vid(),
                code="GEMINI-VISUAL-OBSERVATION",
                title=obs.title or "Visual Label Defect",
                severity=sev,  # type: ignore[arg-type]
                regulation_act="FSSAI / Legal Metrology Multimodal Review",
                gazette_clause="Multimodal Visual Audit",
                box=o_box,
                measured_value=obs.observation[:110],
                required_value="Clear, unambiguous packaging disclosure",
                delta_summary="Flagged by Gemini Multimodal inspection",
                dark_store_impact=["Dark-Store QA Review"],
                remediation=obs.remediation or "Review artwork layout and update per statutory guidance.",
                measurement_callout=(obs.title or "Visual Defect")[:24],
            )
        )

    # Score & Dark-Store Gatekeeper Calculations
    crit_count = sum(1 for v in violations if v.severity == "critical")
    high_count = sum(1 for v in violations if v.severity == "high")
    warn_count = sum(1 for v in violations if v.severity == "warning")

    penalty = crit_count * 22 + high_count * 12 + warn_count * 5
    compliance_score = max(0, min(100, 100 - penalty))

    if crit_count > 0:
        verdict = "BLOCKED — DO NOT PRINT"
        fine_est = "₹1,00,000 – ₹10,00,000 + Full Print-Run Scrap Risk"
    elif high_count > 0 or warn_count > 1:
        verdict = "CONDITIONAL — PRE-PRESS FIXES REQUIRED"
        fine_est = "₹25,000 – ₹1,00,000 (Legal Metrology / FSSAI Compounding)"
    else:
        verdict = "APPROVED FOR FACTORY PRINT"
        fine_est = "₹0 (Statutory & Dark-Store Compliant)"

    # Platform gates
    blinkit_blockers = [v.title for v in violations if any("Blinkit" in imp for imp in v.dark_store_impact) or v.severity == "critical"][:4]
    zepto_blockers = [v.title for v in violations if any("Zepto" in imp for imp in v.dark_store_impact) or v.severity == "critical"][:4]
    amazon_blockers = [v.title for v in violations if any("Amazon" in imp for imp in v.dark_store_impact) or v.severity == "critical"][:4]

    def _gate_status(blockers: list[str], crit: int, high: int) -> tuple[str, int]:
        if crit > 0 or any("Barcode" in b or "Missing" in b or "Prohibited" in b for b in blockers):
            return "DELIST_RISK", max(10, compliance_score - 5)
        if high > 0 or blockers:
            return "HOLD_GRN", max(45, compliance_score)
        return "APPROVED", compliance_score

    b_status, b_score = _gate_status(blinkit_blockers, crit_count, high_count)
    z_status, z_score = _gate_status(zepto_blockers, crit_count, high_count)
    a_status, a_score = _gate_status(amazon_blockers, crit_count, high_count)

    dark_store_gates = [
        DarkStoreGate(platform="Blinkit", status=b_status, score=b_score, blockers=blinkit_blockers),  # type: ignore[arg-type]
        DarkStoreGate(platform="Zepto", status=z_status, score=z_score, blockers=zepto_blockers),  # type: ignore[arg-type]
        DarkStoreGate(platform="Amazon India", status=a_status, score=a_score, blockers=amazon_blockers),  # type: ignore[arg-type]
    ]

    orig_b64, redline_b64 = render_redline_image(
        parsed=parsed,
        violations=violations,
        measurements=measurements,
        audit_id=audit_id,
        pdp_area_cm2=pdp_area_cm2,
        compliance_score=compliance_score,
        verdict=verdict,
        print_run_value_inr=print_run_value_inr,
    )

    if gemini_mode == "cv_vector_local" and not parsed.vector_spans:
        exec_summary = (
            f"Local Computer Vision detected {len(violations)} issues on raster upload ({parsed.die_width_mm}x{parsed.die_height_mm}mm). "
            "Add a Gemini API key in the header to enable full multimodal OCR & health-claim scanning on flat PNG/JPG artwork; "
            "PDF/AI vector die-lines are audited deterministically offline."
        )
    elif crit_count == 0 and high_count == 0:
        exec_summary = (
            f"Label die-line ({eff_pdp_w:.1f}x{eff_pdp_h:.1f}mm PDP, {pdp_area_cm2:.1f} cm² — {thresholds.pdp_tier_label}) "
            f"passed all FSSAI, Legal Metrology & dark-store gates with {compliance_score}/100 compliance score. Safe to release ₹{print_run_value_inr:,} print run."
        )
    else:
        exec_summary = (
            f"HOLD FACTORY PRESS: {crit_count} critical and {high_count} high-severity violations found across {thresholds.pdp_tier_label} "
            f"({pdp_area_cm2:.1f} cm² PDP). Releasing this ₹{print_run_value_inr:,} print run risks instant Blinkit/Zepto delisting and {fine_est}."
        )

    return AuditReport(
        audit_id=audit_id,
        filename=filename,
        file_format=parsed.file_format,
        category=category,
        geometry=geometry,
        print_run_value_inr=print_run_value_inr,
        gemini_mode=gemini_mode,  # type: ignore[arg-type]
        gemini_model_used=gemini_model_used,
        dimensions=DieLineDimensions(
            die_width_mm=parsed.die_width_mm,
            die_height_mm=parsed.die_height_mm,
            pdp_width_mm=round(eff_pdp_w, 2),
            pdp_height_mm=round(eff_pdp_h, 2),
            pdp_area_cm2=pdp_area_cm2,
            pdp_tier_label=thresholds.pdp_tier_label,
            px_per_mm=parsed.px_per_mm,
            image_width_px=w_px,
            image_height_px=h_px,
            calibration_source=parsed.calibration_source,  # type: ignore[arg-type]
            dieline_layers_detected=parsed.dieline_layers,
        ),
        compliance_score=compliance_score,
        print_readiness_verdict=verdict,  # type: ignore[arg-type]
        estimated_fine_exposure_inr=fine_est,
        dark_store_gates=dark_store_gates,
        measurements=measurements,
        violations=violations,
        passed_checks=passed_checks,
        extracted_declarations=ExtractedDeclarations(
            brand_name=ext.brand_name,
            product_name=ext.product_name,
            mrp_text=ext.mrp_text,
            mrp_has_incl_taxes=ext.mrp_has_incl_taxes,
            net_weight_text=ext.net_weight_text,
            fssai_license=ext.fssai_license_text,
            fssai_license_valid_format=fssai_valid_fmt,
            cosmetic_mfg_license=ext.cosmetic_mfg_license_text,
            batch_no=ext.batch_no,
            mfg_date=ext.mfg_date,
            exp_date=ext.exp_date,
            country_of_origin=ext.country_of_origin,
            customer_care_text=ext.customer_care_text,
            customer_care_has_phone_and_email=ext.customer_care_has_phone_and_email,
            veg_non_veg_type=ext.veg_non_veg_type if ext.veg_non_veg_type in ("veg", "non_veg_triangle", "non_veg_legacy_circle", "missing", "not_applicable") else "missing",  # type: ignore[arg-type]
            barcode_detected=bool(ext.barcode_detected or bc_box),
            barcode_value=ext.barcode_value,
            claims_detected=[c.phrase for c in ext.detected_claims],
            ingredients_present=ext.ingredients_present,
            nutrition_table_present=ext.nutrition_table_present,
            allergen_declaration_present=ext.allergen_declaration_present,
        ),
        original_image_b64=orig_b64,
        redline_image_b64=redline_b64,
        summary_executive=exec_summary,
    )
