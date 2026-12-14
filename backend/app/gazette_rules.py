"""Exact statutory gazette thresholds and rule checks for India FSSAI & Legal Metrology."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .models import AuditCategory


@dataclass(frozen=True)
class GazetteThresholds:
    pdp_area_cm2: float
    pdp_tier_label: str
    lmpc_min_font_mm: float
    lmpc_table2_min_font_mm: float
    fssai_min_font_mm: float
    fssai_blown_min_font_mm: float
    veg_symbol_square_mm: float
    veg_symbol_inner_mm: float
    min_width_to_height_ratio: float = 1.0 / 3.0


def compute_pdp_area_cm2(
    pdp_width_mm: float,
    pdp_height_mm: float,
    geometry: str = "rectangular",
    total_surface_area_cm2: Optional[float] = None,
) -> float:
    """Legal Metrology (Packaged Commodities) Rules 2011 — Rule 2(h) PDP area."""
    rect_cm2 = (pdp_width_mm * pdp_height_mm) / 100.0
    if geometry == "cylindrical":
        # Cylindrical: 40% of (height * circumference). If full wrap die-line provided, rect_cm2 * 0.4.
        return round(rect_cm2 * 0.4, 2)
    if geometry == "other":
        if total_surface_area_cm2 is not None and total_surface_area_cm2 > 0:
            return round(total_surface_area_cm2 * 0.4, 2)
        return round(rect_cm2 * 0.4, 2)
    return round(rect_cm2, 2)


def get_gazette_thresholds(pdp_area_cm2: float) -> GazetteThresholds:
    """Return statutory mm thresholds from LMPC Rules 2011 & FSSAI (L&D) Reg. 2020."""
    if pdp_area_cm2 <= 50.0:
        return GazetteThresholds(
            pdp_area_cm2=pdp_area_cm2,
            pdp_tier_label="Up to 50 cm² (Tier 1)",
            lmpc_min_font_mm=1.0,
            lmpc_table2_min_font_mm=1.0,
            fssai_min_font_mm=1.0,
            fssai_blown_min_font_mm=2.0,
            veg_symbol_square_mm=6.0,
            veg_symbol_inner_mm=3.0,
        )
    if pdp_area_cm2 <= 100.0:
        return GazetteThresholds(
            pdp_area_cm2=pdp_area_cm2,
            pdp_tier_label="Above 50 to 100 cm² (Tier 2)",
            lmpc_min_font_mm=1.5,
            lmpc_table2_min_font_mm=1.5,
            fssai_min_font_mm=1.0,
            fssai_blown_min_font_mm=2.0,
            veg_symbol_square_mm=6.0,
            veg_symbol_inner_mm=3.0,
        )
    if pdp_area_cm2 <= 500.0:
        return GazetteThresholds(
            pdp_area_cm2=pdp_area_cm2,
            pdp_tier_label="Above 100 to 500 cm² (Tier 3)",
            lmpc_min_font_mm=2.0,
            lmpc_table2_min_font_mm=2.0,
            fssai_min_font_mm=2.0,
            fssai_blown_min_font_mm=4.0,
            veg_symbol_square_mm=8.0,
            veg_symbol_inner_mm=4.0,
        )
    if pdp_area_cm2 <= 2500.0:
        return GazetteThresholds(
            pdp_area_cm2=pdp_area_cm2,
            pdp_tier_label="Above 500 to 2500 cm² (Tier 4)",
            lmpc_min_font_mm=4.0,
            lmpc_table2_min_font_mm=3.0,
            fssai_min_font_mm=4.0,
            fssai_blown_min_font_mm=6.0,
            veg_symbol_square_mm=12.0,
            veg_symbol_inner_mm=6.0,
        )
    return GazetteThresholds(
        pdp_area_cm2=pdp_area_cm2,
        pdp_tier_label="Above 2500 cm² (Tier 5)",
        lmpc_min_font_mm=6.0,
        lmpc_table2_min_font_mm=6.0,
        fssai_min_font_mm=6.0,
        fssai_blown_min_font_mm=8.0,
        veg_symbol_square_mm=16.0,
        veg_symbol_inner_mm=8.0,
    )


BANNED_DISEASE_CLAIM_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(
            r"\b(cures?|treats?|heals?|prevents?|reverses?)\s+"
            r"(diabetes|cancer|hypertension|bp|blood\s*pressure|arthritis|pcos|pcod|asthma|"
            r"heart\s*disease|obesity|thyroid|kidney|liver|pigmentation|acne|eczema|psoriasis)\b",
            re.I,
        ),
        "Prohibited Therapeutic / Disease-Cure Claim",
        "FSSAI (Advertising & Claims) Reg. 2018 — Reg. 10(1)(a) & Drugs and Magic Remedies Act",
    ),
    (
        re.compile(r"\b(anti[-\s]?diabetic|diabetes\s*(free|care|cure)|lowers?\s*blood\s*sugar\s*for\s*diabetics)\b", re.I),
        "Prohibited Anti-Diabetic / Blood Sugar Cure Claim",
        "FSSAI (Advertising & Claims) Reg. 2018 — Reg. 10(1)",
    ),
    (
        re.compile(r"\b(doctor\s*recommended|clinically\s*proven\s*to\s*cure|medically\s*certified\s*cure|fda\s*approved\s*cure)\b", re.I),
        "Prohibited Medical Endorsement / Unapproved Clinical Claim",
        "FSSAI (Advertising & Claims) Reg. 2018 — Reg. 10(2)",
    ),
]

RESTRICTED_MARKETING_CLAIM_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"\b(100%\s*chemical[-\s]?free|chemical[-\s]?free|zero\s*chemicals?|no\s*chemicals?)\b", re.I),
        "Unsubstantiated 'Chemical-Free' Absolute Claim",
        "FSSAI (Advertising & Claims) Reg. 2018 — Reg. 4 & Schedule V / ASCI Misleading Claims",
    ),
    (
        re.compile(r"\b(100%\s*natural|100%\s*pure|100%\s*organic|completely\s*natural)\b", re.I),
        "Restricted Absolute Purity / Natural Claim (Schedule V)",
        "FSSAI (Advertising & Claims) Reg. 2018 — Schedule V & Trademark Disclaimer Rule",
    ),
    (
        re.compile(r"\b(organic)\b", re.I),
        "'Organic' Claim Requires Jaivik Bharat / NPOP / PGS-India Logo",
        "FSSAI (Organic Foods) Regulations, 2017 — Reg. 4 & 5",
    ),
    (
        re.compile(r"\b(sugar[-\s]?free|zero\s*sugar)\b", re.I),
        "Sugar-Free Claim Requires Polyol / Artificial Sweetener Warning",
        "FSSAI (Labelling & Display) Reg. 2020 — Schedule II & Claims Reg. 2018",
    ),
]


def scan_claims_text(text: str, category: AuditCategory) -> list[dict[str, str]]:
    """Scan extracted label copy for prohibited or restricted claims."""
    findings: list[dict[str, str]] = []
    seen_titles: set[str] = set()

    for pattern, title, clause in BANNED_DISEASE_CLAIM_PATTERNS:
        for m in pattern.finditer(text):
            if title in seen_titles:
                continue
            seen_titles.add(title)
            findings.append(
                {
                    "matched_phrase": m.group(0),
                    "title": title,
                    "severity": "critical",
                    "clause": clause,
                    "code": "FSSAI-AC-R10-PROHIBITED",
                    "remediation": (
                        f"Remove '{m.group(0)}' immediately. Under Section 53 of the FSS Act (and Drugs & Cosmetics Act for cosmetics), "
                        "no food or cosmetic may claim to diagnose, cure, mitigate, treat, or prevent any disease."
                    ),
                }
            )

    for pattern, title, clause in RESTRICTED_MARKETING_CLAIM_PATTERNS:
        for m in pattern.finditer(text):
            if title in seen_titles:
                continue
            seen_titles.add(title)
            # For cosmetics, "100% chemical-free" is also flagged under ASCI / Consumer Protection Act 2019
            if category == "cosmetic" and "FSSAI" in clause and "Chemical-Free" in title:
                clause = "Consumer Protection Act 2019 (Misleading Ads) & ASCI Guidelines / Cosmetics Rules 2020"
            elif category == "cosmetic" and "Organic" in title:
                continue
            findings.append(
                {
                    "matched_phrase": m.group(0),
                    "title": title,
                    "severity": "high",
                    "clause": clause,
                    "code": "FSSAI-AC-SCH5-RESTRICTED",
                    "remediation": (
                        f"Remove or substantiate '{m.group(0)}'. Schedule V forbids '100% pure/natural/chemical-free' unless strict "
                        "compositional proof exists (and if in a brand name, requires a 1.5–3.0 mm front-panel trademark disclaimer)."
                    ),
                }
            )
    return findings


def validate_fssai_license_number(lic: Optional[str]) -> tuple[bool, str]:
    """Validate 14-digit Indian FSSAI license number structure."""
    if not lic:
        return False, "Missing 14-digit FSSAI license number"
    digits = re.sub(r"\D", "", lic)
    if len(digits) != 14:
        return False, f"Found {len(digits)} digits ('{digits}'), statutory FSSAI license must be exactly 14 digits"
    # First digit: 1 (Central/State License) or 2 (Registration)
    if digits[0] not in ("1", "2"):
        return False, f"Invalid license category prefix '{digits[0]}' (must start with 1 or 2)"
    # Digits 1..2 (0-indexed 1:3) are State/UT code 01..38 (or 00 for specific central)
    state_code = int(digits[1:3])
    if state_code > 40:
        return False, f"Invalid state/UT code '{digits[1:3]}' in 14-digit FSSAI number"
    return True, f"Valid 14-digit FSSAI format ({digits})"
