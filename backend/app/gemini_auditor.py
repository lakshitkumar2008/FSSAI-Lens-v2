"""Gemini Multimodal vision extraction + local vector/CV fallback extractor."""

from __future__ import annotations

import os
import re
from typing import Optional

import cv2
from pydantic import BaseModel, Field

from .cv_engine import detect_barcode_regions, detect_veg_nonveg_symbols, norm_to_bounding_box
from .gazette_rules import scan_claims_text
from .models import AuditCategory
from .parsers import ParsedDieLine, VectorTextSpan


class GeminiClaimItem(BaseModel):
    phrase: str = ""
    box: Optional[list[float]] = Field(default=None, description="[ymin, xmin, ymax, xmax] normalized 0-1000")
    severity: str = "high"
    reason: str = ""
    gazette_rule: str = ""


class GeminiObservationItem(BaseModel):
    title: str = ""
    box: Optional[list[float]] = Field(default=None, description="[ymin, xmin, ymax, xmax] normalized 0-1000")
    severity: str = "warning"
    observation: str = ""
    remediation: str = ""


class GeminiVisionExtraction(BaseModel):
    brand_name: Optional[str] = None
    product_name: Optional[str] = None
    brand_logo_box: Optional[list[float]] = Field(default=None, description="[ymin, xmin, ymax, xmax] 0-1000")
    product_title_box: Optional[list[float]] = Field(default=None, description="[ymin, xmin, ymax, xmax] 0-1000")
    pdp_panel_box: Optional[list[float]] = Field(
        default=None,
        description="Principal Display Panel (front panel) [ymin, xmin, ymax, xmax] 0-1000",
    )
    mrp_text: Optional[str] = None
    mrp_box: Optional[list[float]] = None
    mrp_numerals_only_box: Optional[list[float]] = None
    mrp_has_incl_taxes: bool = False
    net_weight_text: Optional[str] = None
    net_weight_box: Optional[list[float]] = None
    net_weight_numerals_only_box: Optional[list[float]] = None
    fssai_license_text: Optional[str] = None
    fssai_box: Optional[list[float]] = None
    fssai_numerals_box: Optional[list[float]] = None
    cosmetic_mfg_license_text: Optional[str] = None
    cosmetic_mfg_license_box: Optional[list[float]] = None
    veg_non_veg_type: str = "missing"
    veg_non_veg_box: Optional[list[float]] = None
    batch_no: Optional[str] = None
    mfg_date: Optional[str] = None
    exp_date: Optional[str] = None
    batch_dates_box: Optional[list[float]] = None
    country_of_origin: Optional[str] = None
    country_of_origin_box: Optional[list[float]] = None
    customer_care_text: Optional[str] = None
    customer_care_box: Optional[list[float]] = None
    customer_care_has_phone_and_email: bool = False
    barcode_detected: bool = False
    barcode_value: Optional[str] = None
    barcode_box: Optional[list[float]] = None
    ingredients_present: bool = False
    ingredients_box: Optional[list[float]] = None
    nutrition_table_present: bool = False
    nutrition_box: Optional[list[float]] = None
    allergen_declaration_present: bool = False
    allergen_box: Optional[list[float]] = None
    full_ocr_text: str = ""
    detected_claims: list[GeminiClaimItem] = Field(default_factory=list)
    additional_visual_observations: list[GeminiObservationItem] = Field(default_factory=list)


def _merge_boxes(spans: list[VectorTextSpan]) -> Optional[list[float]]:
    if not spans:
        return None
    ymin = min(s.bbox_norm[0] for s in spans)
    xmin = min(s.bbox_norm[1] for s in spans)
    ymax = max(s.bbox_norm[2] for s in spans)
    xmax = max(s.bbox_norm[3] for s in spans)
    return [round(ymin, 2), round(xmin, 2), round(ymax, 2), round(xmax, 2)]


def _extract_locally_from_vectors_and_cv(
    parsed: ParsedDieLine, category: AuditCategory
) -> GeminiVisionExtraction:
    """Deterministic extraction from PDF/AI vector text + OpenCV geometry when Gemini key is absent."""
    spans = parsed.vector_spans
    full_text = parsed.full_vector_text

    # Identify brand/product title: largest font spans (top quartile font size)
    brand_box: Optional[list[float]] = None
    product_box: Optional[list[float]] = None
    brand_name: Optional[str] = None
    product_name: Optional[str] = None

    if spans:
        sorted_by_size = sorted(spans, key=lambda s: s.font_size_pt, reverse=True)
        # Filter out single punctuation or huge watermarks
        headline_spans = [
            s
            for s in sorted_by_size
            if len(s.text.strip()) >= 3 and not re.match(r"^(DIE|CUT|FOLD|BLEED|TRIM)", s.text, re.I)
        ]
        if headline_spans:
            brand_name = headline_spans[0].text
            brand_box = list(headline_spans[0].bbox_norm)
            if len(headline_spans) > 1:
                product_name = headline_spans[1].text
                product_box = list(headline_spans[1].bbox_norm)

    def find_spans(pattern: str) -> list[VectorTextSpan]:
        rx = re.compile(pattern, re.I)
        return [s for s in spans if rx.search(s.text)]

    mrp_spans = find_spans(r"(M\.?R\.?P\.?|₹|Rs\.?\s*\d|Incl\.?\s*of\s*all\s*taxes)")
    # Focus specifically on numeric span if available for numeral metrology
    mrp_num_spans = [s for s in mrp_spans if re.search(r"\d", s.text)]
    mrp_text = " ".join(s.text for s in mrp_spans) if mrp_spans else None
    mrp_has_incl = bool(re.search(r"incl\.?\s*(of)?\s*all\s*tax", full_text, re.I))

    net_spans = find_spans(r"(Net\s*(Wt|Weight|Qty|Quantity|Vol|Contents)\.?|\b\d+(\.\d+)?\s*(g|gm|gms|kg|ml|l)\b)")
    # Exclude nutrition per-100g rows by checking for Net or avoiding "per 100g"
    net_spans = [s for s in net_spans if not re.search(r"per\s*100|serving|kcal|protein|fat|carb|sodium|sugar", s.text, re.I)]
    net_num_spans = [s for s in net_spans if re.search(r"\d+\s*(g|gm|gms|kg|ml|l)\b", s.text, re.I)] or net_spans
    net_text = " ".join(s.text for s in net_spans) if net_spans else None

    fssai_spans = find_spans(r"(FSSAI|Lic\.?\s*No\.?|\b[12]\d{11,14}\b)")
    fssai_text = " ".join(s.text for s in fssai_spans) if fssai_spans else None
    lic_match = re.search(r"(?:Lic\.?\s*No\.?[:\s-]*)?(\d{12,16})", fssai_text or full_text, re.I)
    fssai_num_only = lic_match.group(1) if lic_match else None
    fssai_num_spans = [s for s in fssai_spans if re.search(r"\d{8,}", s.text)] or fssai_spans

    cos_spans = find_spans(r"(Mfg\.?\s*Lic\.?\s*No|COS[-\s/]|C-\d+)")
    cos_text = " ".join(s.text for s in cos_spans) if cos_spans else None

    batch_spans = find_spans(r"(Batch|B\.?\s*No\.?|Mfg\.?\s*Date|Exp\.?|Best\s*Before|Use\s*By|PKD)")
    batch_match = re.search(r"(?:Batch\s*No\.?|B\.?\s*No\.?)[:\s-]*([A-Z0-9-]+)", full_text, re.I)
    mfg_match = re.search(r"(?:Mfg\.?\s*(?:Date)?|PKD)[:\s-]*([A-Za-z0-9/\-]+(?:\s+\d{4})?)", full_text, re.I)
    exp_match = re.search(r"(?:Exp\.?\s*(?:Date)?|Best\s*Before|Use\s*(?:By|Before))[:\s-]*([A-Za-z0-9/\-\s]{3,18})", full_text, re.I)

    origin_spans = find_spans(r"(Country\s*of\s*Origin|Made\s*in\s*India|Product\s*of\s*India)")
    origin_text = " ".join(s.text for s in origin_spans) if origin_spans else None

    care_spans = find_spans(r"(Customer\s*Care|Consumer\s*Care|Grievance|Feedback|@|\+91|1800[-\s]?\d)")
    care_text = " ".join(s.text for s in care_spans) if care_spans else None
    has_phone = bool(re.search(r"(\+91|1800|\b\d{10}\b|\d{3,4}[-\s]\d{6,8})", full_text))
    has_email = bool(re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", full_text, re.I))

    ing_spans = find_spans(r"\bIngredients\b")
    nut_spans = find_spans(r"(Nutrition(?:al)?\s*(?:Facts|Information)|Energy\s*\(?\s*kcal|\bRDA\b)")
    alg_spans = find_spans(r"(Allergen|Contains\s*(?:milk|soy|nuts|wheat|gluten|peanuts|tree\s*nuts)|May\s*contain)")

    # OpenCV symbol & barcode detection
    brand_bbox = (
        norm_to_bounding_box(
            brand_box[0], brand_box[1], brand_box[2], brand_box[3],
            parsed.image_width_px, parsed.image_height_px, parsed.px_per_mm
        )
        if brand_box
        else None
    )
    veg_cands = detect_veg_nonveg_symbols(parsed, hint_box=brand_bbox)
    veg_type = "not_applicable" if category == "cosmetic" else "missing"
    veg_box: Optional[list[float]] = None
    if veg_cands:
        top_sym = veg_cands[0]
        veg_type = top_sym["symbol_type"]
        b = top_sym["box"]
        veg_box = [b.ymin, b.xmin, b.ymax, b.xmax]

    barcode_boxes = detect_barcode_regions(parsed)
    ean_match = re.search(r"\b(890\d{10}|\d{13})\b", full_text)
    bc_box: Optional[list[float]] = None
    if barcode_boxes:
        b = barcode_boxes[0]
        bc_box = [b.ymin, b.xmin, b.ymax, b.xmax]

    # Claims scan with exact span bounding box lookup
    claim_findings = scan_claims_text(full_text, category)
    claim_items: list[GeminiClaimItem] = []
    for cf in claim_findings:
        phrase = cf["matched_phrase"]
        phrase_words = [w for w in re.split(r"\s+", phrase.strip()) if len(w) >= 3]
        matching_spans = [
            s
            for s in spans
            if phrase.lower() in s.text.lower()
            or (phrase_words and any(w.lower() in s.text.lower() for w in phrase_words))
        ]
        # Prefer headline / front claims where multiple words match
        if matching_spans and len(phrase_words) >= 2:
            best_line = [
                s for s in matching_spans if sum(1 for w in phrase_words if w.lower() in s.text.lower()) >= 2
            ]
            if best_line:
                matching_spans = best_line
        claim_items.append(
            GeminiClaimItem(
                phrase=phrase,
                box=_merge_boxes(matching_spans),
                severity=cf["severity"],
                reason=cf["title"],
                gazette_rule=cf["clause"],
            )
        )

    pdp_box = list(parsed.trim_box_norm) if parsed.trim_box_norm else [0.0, 0.0, 1000.0, 1000.0]

    return GeminiVisionExtraction(
        brand_name=brand_name,
        product_name=product_name,
        brand_logo_box=brand_box,
        product_title_box=product_box,
        pdp_panel_box=pdp_box,
        mrp_text=mrp_text,
        mrp_box=_merge_boxes(mrp_spans),
        mrp_numerals_only_box=_merge_boxes(mrp_num_spans),
        mrp_has_incl_taxes=mrp_has_incl,
        net_weight_text=net_text,
        net_weight_box=_merge_boxes(net_spans),
        net_weight_numerals_only_box=_merge_boxes(net_num_spans),
        fssai_license_text=fssai_num_only or fssai_text,
        fssai_box=_merge_boxes(fssai_spans),
        fssai_numerals_box=_merge_boxes(fssai_num_spans),
        cosmetic_mfg_license_text=cos_text,
        cosmetic_mfg_license_box=_merge_boxes(cos_spans),
        veg_non_veg_type=veg_type,
        veg_non_veg_box=veg_box,
        batch_no=batch_match.group(1) if batch_match else None,
        mfg_date=mfg_match.group(1) if mfg_match else None,
        exp_date=exp_match.group(1).strip() if exp_match else None,
        batch_dates_box=_merge_boxes(batch_spans),
        country_of_origin=origin_text,
        country_of_origin_box=_merge_boxes(origin_spans),
        customer_care_text=care_text,
        customer_care_box=_merge_boxes(care_spans),
        customer_care_has_phone_and_email=has_phone and has_email,
        barcode_detected=bool(barcode_boxes or ean_match),
        barcode_value=ean_match.group(1) if ean_match else None,
        barcode_box=bc_box,
        ingredients_present=bool(ing_spans),
        ingredients_box=_merge_boxes(ing_spans),
        nutrition_table_present=bool(nut_spans),
        nutrition_box=_merge_boxes(nut_spans),
        allergen_declaration_present=bool(alg_spans),
        allergen_box=_merge_boxes(alg_spans),
        full_ocr_text=full_text,
        detected_claims=claim_items,
        additional_visual_observations=[],
    )


def run_multimodal_extraction(
    parsed: ParsedDieLine,
    category: AuditCategory,
    api_key: Optional[str] = None,
    preferred_model: str = "gemini-2.5-flash",
) -> tuple[GeminiVisionExtraction, str, Optional[str]]:
    """Run Gemini Multimodal vision inspection when API key is provided; else local fallback."""
    resolved_key = (
        (api_key or "").strip()
        or os.environ.get("GEMINI_API_KEY", "").strip()
        or os.environ.get("GOOGLE_API_KEY", "").strip()
    )

    if not resolved_key:
        local_res = _extract_locally_from_vectors_and_cv(parsed, category)
        return local_res, "cv_vector_local", None

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=resolved_key)
    ok, png_buf = cv2.imencode(".png", parsed.image_bgr)
    if not ok:
        raise RuntimeError("Failed to encode label die-line image for Gemini Multimodal.")

    vector_hint = ""
    if parsed.full_vector_text:
        snippet = parsed.full_vector_text[:2800]
        vector_hint = f"\n\nExtracted PDF/AI Vector Text (use to cross-verify exact spelling & numerals):\n{snippet}"

    prompt = (
        f"You are an expert Indian FSSAI (Food Safety and Standards Authority of India), CDSCO Cosmetics Rules 2020, "
        f"and Legal Metrology (Packaged Commodities) Rules 2011 packaging compliance auditor inspecting a {category.upper()} "
        f"label die-line ({parsed.die_width_mm}mm x {parsed.die_height_mm}mm).\n\n"
        "Inspect the entire packaging artwork image carefully and extract ALL bounding boxes in normalized [ymin, xmin, ymax, xmax] "
        "coordinates (0 to 1000 scale, top-left origin) and exact verbatim text for:\n"
        "1. Brand logo and Product title (and the Principal Display Panel / front panel boundary).\n"
        "2. Retail Sale Price (MRP) block AND tight box around the MRP numerals alone (check if 'Inclusive of all taxes' is present).\n"
        "3. Net Quantity / Net Weight block AND tight box around the weight/volume numerals.\n"
        "4. FSSAI logo + 14-digit license number (for food) OR Manufacturing License No. (for cosmetics).\n"
        "5. Veg/Non-Veg symbol: classify strictly as 'veg' (green circle in green square), 'non_veg_triangle' (brown triangle in brown square, 2020 rule), "
        "'non_veg_legacy_circle' (brown circle in brown square - non-compliant legacy), 'missing', or 'not_applicable' (cosmetics).\n"
        "6. Batch No., Manufacturing Date, Expiry / Best Before Date.\n"
        "7. Country of Origin, Consumer Care details (check if BOTH phone and email exist), Ingredients list, Nutrition Facts table, Allergen declaration, and EAN/UPC Barcode.\n"
        "8. EVERY banned, misleading, or restricted claim under FSSAI (Advertising & Claims) Reg. 2018 or Cosmetics Rules 2020 — "
        "including disease-cure claims ('cures diabetes', 'treats hypertension', 'anti-cancer'), '100% chemical-free', '100% natural', "
        "'100% pure', 'doctor recommended', 'organic' without Jaivik Bharat, or deceptive food imagery vs ingredients.\n"
        "9. Any additional visual defects (low contrast FSSAI number, crowded MRP margins, missing trademark disclaimer)."
        f"{vector_hint}"
    )

    response = client.models.generate_content(
        model=preferred_model,
        contents=[
            types.Part.from_bytes(data=png_buf.tobytes(), mime_type="image/png"),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=GeminiVisionExtraction,
            temperature=0.1,
        ),
    )

    if not response.text:
        local_res = _extract_locally_from_vectors_and_cv(parsed, category)
        return local_res, "cv_vector_local", None

    parsed_json = GeminiVisionExtraction.model_validate_json(response.text)

    # Also merge deterministic regex claim findings on full_ocr_text so zero banned phrases slip through
    combined_text = f"{parsed_json.full_ocr_text}\n{parsed.full_vector_text}".strip()
    deterministic_claims = scan_claims_text(combined_text, category)
    existing_phrases = {c.phrase.lower().strip() for c in parsed_json.detected_claims}
    for dc in deterministic_claims:
        if dc["matched_phrase"].lower().strip() not in existing_phrases:
            parsed_json.detected_claims.append(
                GeminiClaimItem(
                    phrase=dc["matched_phrase"],
                    box=None,
                    severity=dc["severity"],
                    reason=dc["title"],
                    gazette_rule=dc["clause"],
                )
            )

    return parsed_json, "gemini_multimodal", preferred_model
