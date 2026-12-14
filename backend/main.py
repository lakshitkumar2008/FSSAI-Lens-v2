"""FastAPI application for FSSAI-Lens Packaging & Dark-Store Compliance Auditor."""

from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .app.audit_orchestrator import run_compliance_audit
from .app.models import AuditCategory, AuditReport, PackageGeometry
from .app.pdf_exporter import build_audit_pdf_bytes
from .app.sample_generator import SAMPLES_REGISTRY, get_sample_bytes


app = FastAPI(
    title="FSSAI-Lens Compliance Auditor API",
    version="1.0.0",
    description="Computer Vision + Gemini Multimodal pre-press compliance auditor for Indian D2C packaging.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    env_key_configured = bool(
        os.environ.get("GEMINI_API_KEY", "").strip()
        or os.environ.get("GOOGLE_API_KEY", "").strip()
    )
    return {
        "status": "ok",
        "gemini_env_configured": env_key_configured,
        "supported_formats": [".pdf", ".ai", ".svg", ".png", ".jpg", ".jpeg", ".webp"],
    }


@app.get("/api/samples")
def list_samples() -> list[dict]:
    return [
        {k: v for k, v in item.items() if k != "generator"}
        for item in SAMPLES_REGISTRY.values()
    ]


@app.get("/api/samples/{sample_id}/file")
def download_sample_file(sample_id: str) -> Response:
    if sample_id not in SAMPLES_REGISTRY:
        raise HTTPException(status_code=404, detail="Sample not found")
    meta = SAMPLES_REGISTRY[sample_id]
    pdf_bytes = get_sample_bytes(sample_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{meta["filename"]}"'},
    )


@app.post("/api/audit/sample/{sample_id}", response_model=AuditReport)
def audit_sample(
    sample_id: str,
    print_run_value_inr: int = Form(500000),
    preferred_model: str = Form("gemini-2.5-flash"),
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> AuditReport:
    if sample_id not in SAMPLES_REGISTRY:
        raise HTTPException(status_code=404, detail="Sample not found")
    meta = SAMPLES_REGISTRY[sample_id]
    pdf_bytes = get_sample_bytes(sample_id)
    return run_compliance_audit(
        filename=meta["filename"],
        file_bytes=pdf_bytes,
        category=meta["category"],
        geometry=meta["geometry"],
        print_run_value_inr=print_run_value_inr,
        api_key=x_gemini_api_key,
        preferred_model=preferred_model,
    )


@app.post("/api/audit", response_model=AuditReport)
async def audit_uploaded_dieline(
    file: UploadFile = File(...),
    category: AuditCategory = Form("food"),
    geometry: PackageGeometry = Form("rectangular"),
    die_width_mm: Optional[float] = Form(None),
    die_height_mm: Optional[float] = Form(None),
    pdp_width_mm: Optional[float] = Form(None),
    pdp_height_mm: Optional[float] = Form(None),
    print_run_value_inr: int = Form(500000),
    calibration_source_hint: Optional[str] = Form(None),
    preferred_model: str = Form("gemini-2.5-flash"),
    x_gemini_api_key: Optional[str] = Header(default=None),
) -> AuditReport:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing uploaded filename")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        return run_compliance_audit(
            filename=file.filename,
            file_bytes=raw,
            category=category,
            geometry=geometry,
            die_width_mm=die_width_mm,
            die_height_mm=die_height_mm,
            pdp_width_mm=pdp_width_mm,
            pdp_height_mm=pdp_height_mm,
            print_run_value_inr=print_run_value_inr,
            api_key=x_gemini_api_key,
            preferred_model=preferred_model,
            calibration_source_hint=calibration_source_hint,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        return JSONResponse(status_code=500, content={"detail": f"Audit failed: {exc}"})


@app.post("/api/export-pdf")
def export_audit_pdf(report: AuditReport) -> Response:
    pdf_bytes = build_audit_pdf_bytes(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="FSSAI-Lens-Audit-{report.audit_id}.pdf"'
        },
    )
