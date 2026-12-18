"""Automated unit and integration tests for FSSAI-Lens compliance engine."""

from __future__ import annotations

import pymupdf as fitz
from fastapi.testclient import TestClient

from backend.app.audit_orchestrator import run_compliance_audit
from backend.app.gazette_rules import (
    compute_pdp_area_cm2,
    get_gazette_thresholds,
    scan_claims_text,
    validate_fssai_license_number,
)
from backend.app.sample_generator import get_sample_bytes
from backend.main import app


client = TestClient(app)


def test_gazette_pdp_thresholds() -> None:
    assert compute_pdp_area_cm2(100, 50, "rectangular") == 50.0
    assert compute_pdp_area_cm2(200, 100, "cylindrical") == 80.0

    t1 = get_gazette_thresholds(45.0)
    assert t1.lmpc_min_font_mm == 1.0
    assert t1.veg_symbol_square_mm == 6.0

    t3 = get_gazette_thresholds(195.5)
    assert t3.lmpc_min_font_mm == 2.0
    assert t3.veg_symbol_square_mm == 8.0

    t4 = get_gazette_thresholds(600.0)
    assert t4.lmpc_min_font_mm == 4.0
    assert t4.veg_symbol_square_mm == 12.0


def test_fssai_license_and_claim_scanner() -> None:
    ok, _ = validate_fssai_license_number("10021022000485")
    assert ok is True

    bad_len, _ = validate_fssai_license_number("1001902200123")
    assert bad_len is False

    bad_prefix, _ = validate_fssai_license_number("90021022000485")
    assert bad_prefix is False

    claims = scan_claims_text("Cures Diabetes Naturally! 100% Chemical-Free Superfood", "food")
    codes = {c["code"] for c in claims}
    assert "FSSAI-AC-R10-PROHIBITED" in codes
    assert "FSSAI-AC-SCH5-RESTRICTED" in codes


def test_diabcare_sample_flags_all_statutory_violations() -> None:
    pdf_bytes = get_sample_bytes("diabcare-bar")
    report = run_compliance_audit(
        filename="diabcare_protein_bar_dieline.pdf",
        file_bytes=pdf_bytes,
        category="food",
        geometry="rectangular",
        print_run_value_inr=500000,
    )
    codes = {v.code for v in report.violations}
    assert report.print_readiness_verdict == "BLOCKED — DO NOT PRINT"
    assert report.compliance_score < 50
    assert "FSSAI-AC-R10-CLAIM" in codes
    assert "FSSAI-AC-SCH5-CLAIM" in codes
    assert "FSSAI-SCH2-VEG-SIZE" in codes
    assert "FSSAI-R5-VEG-PROXIMITY" in codes
    assert "LMPC-R7-MRP-FONT" in codes
    assert "LMPC-R8-MRP-CLEARZONE" in codes
    assert "FSSAI-R5-LIC-INVALID" in codes
    assert "FSSAI-R5-ALLERGEN-MISSING" in codes
    assert any(g.status == "DELIST_RISK" for g in report.dark_store_gates)
    assert report.redline_image_b64.startswith("data:image/png;base64,")


def test_cosmetic_sample_flags_cdsco_and_barcode() -> None:
    pdf_bytes = get_sample_bytes("glowbotanics-serum")
    report = run_compliance_audit(
        filename="glowbotanics_serum_carton_dieline.pdf",
        file_bytes=pdf_bytes,
        category="cosmetic",
        geometry="rectangular",
    )
    codes = {v.code for v in report.violations}
    assert "CDSCO-R34-MFGLIC-MISSING" in codes
    assert "DARKSTORE-EAN13-MISSING" in codes
    assert "LMPC-R6-ORIGIN-MISSING" in codes
    assert "FSSAI-AC-R10-CLAIM" in codes


def test_compliant_oats_sample_passes() -> None:
    pdf_bytes = get_sample_bytes("pureharvest-oats")
    report = run_compliance_audit(
        filename="pureharvest_rolled_oats_compliant.pdf",
        file_bytes=pdf_bytes,
        category="food",
        geometry="rectangular",
    )
    assert report.print_readiness_verdict == "APPROVED FOR FACTORY PRINT"
    assert report.compliance_score >= 90
    assert len(report.violations) == 0
    assert all(g.status == "APPROVED" for g in report.dark_store_gates)


def test_raster_png_upload_and_pdf_export_endpoints() -> None:
    # Render compliant oats PDF to PNG bytes to verify raster PNG upload pipeline
    pdf_bytes = get_sample_bytes("pureharvest-oats")
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pix = doc[0].get_pixmap(dpi=200)
    png_bytes = pix.tobytes("png")
    doc.close()

    res = client.post(
        "/api/audit",
        files={"file": ("oats_label.png", png_bytes, "image/png")},
        data={"category": "food", "die_width_mm": "210", "die_height_mm": "150"},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["dimensions"]["die_width_mm"] == 210.0
    assert payload["extracted_declarations"]["barcode_detected"] is True
    assert payload["extracted_declarations"]["veg_non_veg_type"] == "veg"

    # Verify PDF certificate export from sample audit
    sample_res = client.post("/api/audit/sample/diabcare-bar")
    assert sample_res.status_code == 200
    export_res = client.post("/api/export-pdf", json=sample_res.json())
    assert export_res.status_code == 200
    assert export_res.content[:4] == b"%PDF"
