export type AuditCategory = 'food' | 'cosmetic';
export type PackageGeometry = 'rectangular' | 'cylindrical' | 'other';
export type SeverityLevel = 'critical' | 'high' | 'warning' | 'pass';

export interface BoundingBox {
  ymin: number;
  xmin: number;
  ymax: number;
  xmax: number;
  x_mm: number;
  y_mm: number;
  w_mm: number;
  h_mm: number;
  x_px: number;
  y_px: number;
  w_px: number;
  h_px: number;
}

export interface ClearZoneMetrics {
  top_mm: number;
  bottom_mm: number;
  left_mm: number;
  right_mm: number;
  required_vertical_mm: number;
  required_horizontal_mm: number;
  is_compliant: boolean;
}

export interface MetrologyMeasurement {
  element_type: string;
  label: string;
  box: BoundingBox;
  measured_height_mm: number | null;
  required_min_height_mm: number | null;
  width_to_height_ratio: number | null;
  clear_zone: ClearZoneMetrics | null;
  distance_to_brand_mm: number | null;
  contrast_ratio: number | null;
  measurement_source: 'pdf_vector' | 'opencv_cv' | 'gemini_vision' | 'hybrid';
  extracted_text: string | null;
  is_compliant: boolean;
}

export interface ComplianceViolation {
  id: string;
  code: string;
  title: string;
  severity: SeverityLevel;
  regulation_act: string;
  gazette_clause: string;
  box: BoundingBox | null;
  measured_value: string;
  required_value: string;
  delta_summary: string;
  dark_store_impact: string[];
  remediation: string;
  measurement_callout: string;
}

export interface DieLineDimensions {
  die_width_mm: number;
  die_height_mm: number;
  pdp_width_mm: number;
  pdp_height_mm: number;
  pdp_area_cm2: number;
  pdp_tier_label: string;
  px_per_mm: number;
  image_width_px: number;
  image_height_px: number;
  calibration_source: 'pdf_trimbox' | 'user_mm' | 'reference_ruler' | 'preset_dieline';
  dieline_layers_detected: string[];
}

export interface DarkStoreGate {
  platform: 'Blinkit' | 'Zepto' | 'Amazon India';
  status: 'DELIST_RISK' | 'HOLD_GRN' | 'APPROVED';
  score: number;
  blockers: string[];
}

export interface ExtractedDeclarations {
  brand_name: string | null;
  product_name: string | null;
  mrp_text: string | null;
  mrp_has_incl_taxes: boolean;
  net_weight_text: string | null;
  fssai_license: string | null;
  fssai_license_valid_format: boolean | null;
  cosmetic_mfg_license: string | null;
  batch_no: string | null;
  mfg_date: string | null;
  exp_date: string | null;
  country_of_origin: string | null;
  customer_care_text: string | null;
  customer_care_has_phone_and_email: boolean;
  veg_non_veg_type: 'veg' | 'non_veg_triangle' | 'non_veg_legacy_circle' | 'missing' | 'not_applicable' | null;
  barcode_detected: boolean;
  barcode_value: string | null;
  claims_detected: string[];
  ingredients_present: boolean;
  nutrition_table_present: boolean;
  allergen_declaration_present: boolean;
}

export interface AuditReport {
  audit_id: string;
  filename: string;
  file_format: string;
  category: AuditCategory;
  geometry: PackageGeometry;
  print_run_value_inr: number;
  gemini_mode: 'gemini_multimodal' | 'cv_vector_local';
  gemini_model_used: string | null;
  dimensions: DieLineDimensions;
  compliance_score: number;
  print_readiness_verdict:
    | 'BLOCKED — DO NOT PRINT'
    | 'CONDITIONAL — PRE-PRESS FIXES REQUIRED'
    | 'APPROVED FOR FACTORY PRINT';
  estimated_fine_exposure_inr: string;
  dark_store_gates: DarkStoreGate[];
  measurements: MetrologyMeasurement[];
  violations: ComplianceViolation[];
  passed_checks: ComplianceViolation[];
  extracted_declarations: ExtractedDeclarations;
  original_image_b64: string;
  redline_image_b64: string;
  summary_executive: string;
}

export interface SampleMetadata {
  id: string;
  title: string;
  subtitle: string;
  filename: string;
  category: AuditCategory;
  geometry: PackageGeometry;
  die_width_mm: number;
  die_height_mm: number;
}
