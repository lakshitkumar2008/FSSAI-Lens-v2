from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


AuditCategory = Literal["food", "cosmetic"]
PackageGeometry = Literal["rectangular", "cylindrical", "other"]
SeverityLevel = Literal["critical", "high", "warning", "pass"]


class BoundingBox(BaseModel):
    """Normalized [0..1000] plus millimeter and pixel coordinates."""

    ymin: float = Field(..., ge=0, le=1000)
    xmin: float = Field(..., ge=0, le=1000)
    ymax: float = Field(..., ge=0, le=1000)
    xmax: float = Field(..., ge=0, le=1000)
    x_mm: float = 0.0
    y_mm: float = 0.0
    w_mm: float = 0.0
    h_mm: float = 0.0
    x_px: int = 0
    y_px: int = 0
    w_px: int = 0
    h_px: int = 0


class ClearZoneMetrics(BaseModel):
    top_mm: float
    bottom_mm: float
    left_mm: float
    right_mm: float
    required_vertical_mm: float
    required_horizontal_mm: float
    is_compliant: bool


class MetrologyMeasurement(BaseModel):
    element_type: str
    label: str
    box: BoundingBox
    measured_height_mm: Optional[float] = None
    required_min_height_mm: Optional[float] = None
    width_to_height_ratio: Optional[float] = None
    clear_zone: Optional[ClearZoneMetrics] = None
    distance_to_brand_mm: Optional[float] = None
    contrast_ratio: Optional[float] = None
    measurement_source: Literal["pdf_vector", "opencv_cv", "gemini_vision", "hybrid"] = "hybrid"
    extracted_text: Optional[str] = None
    is_compliant: bool = True


class ComplianceViolation(BaseModel):
    id: str
    code: str
    title: str
    severity: SeverityLevel
    regulation_act: str
    gazette_clause: str
    box: Optional[BoundingBox] = None
    measured_value: str
    required_value: str
    delta_summary: str
    dark_store_impact: list[str] = Field(default_factory=list)
    remediation: str
    measurement_callout: str


class DieLineDimensions(BaseModel):
    die_width_mm: float
    die_height_mm: float
    pdp_width_mm: float
    pdp_height_mm: float
    pdp_area_cm2: float
    pdp_tier_label: str
    px_per_mm: float
    image_width_px: int
    image_height_px: int
    calibration_source: Literal["pdf_trimbox", "user_mm", "reference_ruler", "preset_dieline"]
    dieline_layers_detected: list[str] = Field(default_factory=list)


class DarkStoreGate(BaseModel):
    platform: Literal["Blinkit", "Zepto", "Amazon India"]
    status: Literal["DELIST_RISK", "HOLD_GRN", "APPROVED"]
    score: int
    blockers: list[str] = Field(default_factory=list)


class ExtractedDeclarations(BaseModel):
    brand_name: Optional[str] = None
    product_name: Optional[str] = None
    mrp_text: Optional[str] = None
    mrp_has_incl_taxes: bool = False
    net_weight_text: Optional[str] = None
    fssai_license: Optional[str] = None
    fssai_license_valid_format: Optional[bool] = None
    cosmetic_mfg_license: Optional[str] = None
    batch_no: Optional[str] = None
    mfg_date: Optional[str] = None
    exp_date: Optional[str] = None
    country_of_origin: Optional[str] = None
    customer_care_text: Optional[str] = None
    customer_care_has_phone_and_email: bool = False
    veg_non_veg_type: Optional[Literal["veg", "non_veg_triangle", "non_veg_legacy_circle", "missing", "not_applicable"]] = None
    barcode_detected: bool = False
    barcode_value: Optional[str] = None
    claims_detected: list[str] = Field(default_factory=list)
    ingredients_present: bool = False
    nutrition_table_present: bool = False
    allergen_declaration_present: bool = False


class AuditReport(BaseModel):
    audit_id: str
    filename: str
    file_format: str
    category: AuditCategory
    geometry: PackageGeometry
    print_run_value_inr: int
    gemini_mode: Literal["gemini_multimodal", "cv_vector_local"]
    gemini_model_used: Optional[str] = None
    dimensions: DieLineDimensions
    compliance_score: int
    print_readiness_verdict: Literal[
        "BLOCKED — DO NOT PRINT",
        "CONDITIONAL — PRE-PRESS FIXES REQUIRED",
        "APPROVED FOR FACTORY PRINT",
    ]
    estimated_fine_exposure_inr: str
    dark_store_gates: list[DarkStoreGate]
    measurements: list[MetrologyMeasurement]
    violations: list[ComplianceViolation]
    passed_checks: list[ComplianceViolation]
    extracted_declarations: ExtractedDeclarations
    original_image_b64: str
    redline_image_b64: str
    summary_executive: str
