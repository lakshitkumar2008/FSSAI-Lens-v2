"""Die-line file parser for PDF, Adobe Illustrator (.ai), SVG, and raster artwork."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Optional

import cv2
import pymupdf as fitz # PyMuPDF
import numpy as np
from PIL import Image


PT_TO_MM = 25.4 / 72.0


@dataclass
class VectorTextSpan:
    text: str
    font_name: str
    font_size_pt: float
    estimated_cap_mm: float
    bbox_pt: tuple[float, float, float, float]
    bbox_norm: tuple[float, float, float, float]  # ymin, xmin, ymax, xmax in [0..1000]
    color_rgb: tuple[int, int, int]


@dataclass
class ParsedDieLine:
    image_bgr: np.ndarray
    image_width_px: int
    image_height_px: int
    die_width_mm: float
    die_height_mm: float
    px_per_mm: float
    file_format: str
    calibration_source: str
    dieline_layers: list[str] = field(default_factory=list)
    vector_spans: list[VectorTextSpan] = field(default_factory=list)
    full_vector_text: str = ""
    trim_box_norm: Optional[tuple[float, float, float, float]] = None


def _int_color_to_rgb(color_int: int) -> tuple[int, int, int]:
    r = (color_int >> 16) & 255
    g = (color_int >> 8) & 255
    b = color_int & 255
    return (r, g, b)


def _extract_pdf_layers(doc: fitz.Document, page: fitz.Page) -> list[str]:
    layers: list[str] = []
    try:
        ocgs = doc.get_ocgs()
        for info in ocgs.values():
            name = str(info.get("name", "")).strip()
            if name and name not in layers:
                layers.append(name)
    except Exception:
        pass

    # Also detect magenta/cyan die-line strokes often used for CutContour/Crease
    try:
        drawings = page.get_drawings()
        for d in drawings[:300]:
            stroke = d.get("color")
            if stroke and len(stroke) == 3:
                r, g, b = stroke
                if r > 0.85 and g < 0.2 and b > 0.7 and "CutContour (Magenta Stroke)" not in layers:
                    layers.append("CutContour (Magenta Stroke)")
                elif r < 0.2 and g > 0.7 and b > 0.85 and "Fold/Crease (Cyan Stroke)" not in layers:
                    layers.append("Fold/Crease (Cyan Stroke)")
    except Exception:
        pass

    return layers


def _parse_pdf_or_ai(
    data: bytes,
    ext: str,
    user_width_mm: Optional[float],
    user_height_mm: Optional[float],
) -> ParsedDieLine:
    doc = fitz.open(stream=data, filetype="pdf")
    if doc.page_count == 0:
        raise ValueError("Uploaded PDF/AI document contains zero pages.")

    page = doc[0]
    crop_rect = page.cropbox
    trim_rect = page.trimbox if hasattr(page, "trimbox") and page.trimbox else crop_rect

    page_w_mm = crop_rect.width * PT_TO_MM
    page_h_mm = crop_rect.height * PT_TO_MM

    calibration_source = "pdf_trimbox"
    if user_width_mm and user_width_mm > 0:
        scale_override = user_width_mm / max(page_w_mm, 1e-6)
        page_w_mm = user_width_mm
        page_h_mm = user_height_mm if (user_height_mm and user_height_mm > 0) else page_h_mm * scale_override
        calibration_source = "user_mm"

    # Render target ~2000px on longest side for high-precision CV metrology
    longest_pt = max(crop_rect.width, crop_rect.height, 1.0)
    zoom = min(max(2000.0 / longest_pt, 1.5), 4.5)
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)

    img_rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGBA2BGR)
    else:
        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)

    px_per_mm = pix.width / max(page_w_mm, 1e-6)

    trim_box_norm: Optional[tuple[float, float, float, float]] = None
    if trim_rect and (trim_rect.width < crop_rect.width - 1 or trim_rect.height < crop_rect.height - 1):
        ymin = max(0.0, min(1000.0, ((trim_rect.y0 - crop_rect.y0) / crop_rect.height) * 1000.0))
        xmin = max(0.0, min(1000.0, ((trim_rect.x0 - crop_rect.x0) / crop_rect.width) * 1000.0))
        ymax = max(0.0, min(1000.0, ((trim_rect.y1 - crop_rect.y0) / crop_rect.height) * 1000.0))
        xmax = max(0.0, min(1000.0, ((trim_rect.x1 - crop_rect.x0) / crop_rect.width) * 1000.0))
        trim_box_norm = (ymin, xmin, ymax, xmax)

    vector_spans: list[VectorTextSpan] = []
    text_chunks: list[str] = []
    scale_factor = page_w_mm / max(crop_rect.width * PT_TO_MM, 1e-6)

    text_dict = page.get_text("dict")
    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            line_parts: list[str] = []
            for span in line.get("spans", []):
                raw_txt = str(span.get("text", "")).strip()
                if not raw_txt:
                    continue
                line_parts.append(raw_txt)
                x0, y0, x1, y1 = span["bbox"]
                ymin = max(0.0, min(1000.0, ((y0 - crop_rect.y0) / crop_rect.height) * 1000.0))
                xmin = max(0.0, min(1000.0, ((x0 - crop_rect.x0) / crop_rect.width) * 1000.0))
                ymax = max(0.0, min(1000.0, ((y1 - crop_rect.y0) / crop_rect.height) * 1000.0))
                xmax = max(0.0, min(1000.0, ((x1 - crop_rect.x0) / crop_rect.width) * 1000.0))
                font_pt = float(span.get("size", 0.0))
                # Latin numeral/cap height is ~0.72 of font em-size
                cap_mm = round(font_pt * PT_TO_MM * 0.72 * scale_factor, 3)
                vector_spans.append(
                    VectorTextSpan(
                        text=raw_txt,
                        font_name=str(span.get("font", "")),
                        font_size_pt=round(font_pt, 2),
                        estimated_cap_mm=cap_mm,
                        bbox_pt=(x0, y0, x1, y1),
                        bbox_norm=(ymin, xmin, ymax, xmax),
                        color_rgb=_int_color_to_rgb(int(span.get("color", 0))),
                    )
                )
            if line_parts:
                text_chunks.append(" ".join(line_parts))

    layers = _extract_pdf_layers(doc, page)
    doc.close()

    return ParsedDieLine(
        image_bgr=img_bgr,
        image_width_px=pix.width,
        image_height_px=pix.height,
        die_width_mm=round(page_w_mm, 2),
        die_height_mm=round(page_h_mm, 2),
        px_per_mm=round(px_per_mm, 4),
        file_format="ADOBE_AI_PDF" if ext == ".ai" else "PDF",
        calibration_source=calibration_source,
        dieline_layers=layers,
        vector_spans=vector_spans,
        full_vector_text="\n".join(text_chunks),
        trim_box_norm=trim_box_norm,
    )


def _parse_svg(
    data: bytes,
    user_width_mm: Optional[float],
    user_height_mm: Optional[float],
) -> ParsedDieLine:
    # PyMuPDF handles SVG directly via filetype="svg" -> convert to PDF in-memory for crisp rendering
    svg_doc = fitz.open(stream=data, filetype="svg")
    pdf_bytes = svg_doc.convert_to_pdf()
    svg_doc.close()

    # Check if SVG root specifies physical mm dimensions
    svg_head = data[:2048].decode("utf-8", errors="ignore")
    if user_width_mm is None:
        w_match = re.search(r'width=["\']([\d.]+)\s*(mm|cm)["\']', svg_head, re.I)
        h_match = re.search(r'height=["\']([\d.]+)\s*(mm|cm)["\']', svg_head, re.I)
        if w_match:
            val = float(w_match.group(1))
            user_width_mm = val * 10.0 if w_match.group(2).lower() == "cm" else val
        if h_match:
            val = float(h_match.group(1))
            user_height_mm = val * 10.0 if h_match.group(2).lower() == "cm" else val

    parsed = _parse_pdf_or_ai(pdf_bytes, ".svg", user_width_mm, user_height_mm)
    parsed.file_format = "SVG"
    return parsed


def _parse_raster(
    data: bytes,
    ext: str,
    user_width_mm: Optional[float],
    user_height_mm: Optional[float],
    calibration_source_hint: Optional[str] = None,
) -> ParsedDieLine:
    pil_img = Image.open(io.BytesIO(data))
    dpi_info = pil_img.info.get("dpi")
    pil_rgb = pil_img.convert("RGB")
    img_np = np.array(pil_rgb)
    img_bgr = cv2.cvtColor(img_np, cv2.COLOR_RGB2BGR)
    h_px, w_px = img_bgr.shape[:2]

    # Upscale small images moderately if needed? No, keep original px and calibrate px_per_mm accurately
    calibration_source = calibration_source_hint or "user_mm"
    if user_width_mm and user_width_mm > 0:
        die_w_mm = float(user_width_mm)
        die_h_mm = float(user_height_mm) if (user_height_mm and user_height_mm > 0) else die_w_mm * (h_px / max(w_px, 1))
    elif dpi_info and isinstance(dpi_info, (tuple, list)) and len(dpi_info) >= 2 and dpi_info[0] >= 72:
        dpi_x = float(dpi_info[0])
        dpi_y = float(dpi_info[1]) if dpi_info[1] >= 72 else dpi_x
        die_w_mm = (w_px / dpi_x) * 25.4
        die_h_mm = (h_px / dpi_y) * 25.4
        # Guard against bogus 72dpi screen exports claiming 800mm posters for normal labels
        if die_w_mm > 600.0 and dpi_x <= 96.0:
            die_w_mm = 160.0
            die_h_mm = die_w_mm * (h_px / max(w_px, 1))
            calibration_source = "preset_dieline"
        else:
            calibration_source = "user_mm"
    else:
        die_w_mm = 160.0
        die_h_mm = die_w_mm * (h_px / max(w_px, 1))
        calibration_source = "preset_dieline"

    px_per_mm = w_px / max(die_w_mm, 1e-6)

    return ParsedDieLine(
        image_bgr=img_bgr,
        image_width_px=w_px,
        image_height_px=h_px,
        die_width_mm=round(die_w_mm, 2),
        die_height_mm=round(die_h_mm, 2),
        px_per_mm=round(px_per_mm, 4),
        file_format=ext.lstrip(".").upper() or "PNG",
        calibration_source=calibration_source,
        dieline_layers=[],
        vector_spans=[],
        full_vector_text="",
    )


def parse_dieline_file(
    filename: str,
    data: bytes,
    user_width_mm: Optional[float] = None,
    user_height_mm: Optional[float] = None,
    calibration_source_hint: Optional[str] = None,
) -> ParsedDieLine:
    """Ingest PDF, Adobe .ai, SVG, or raster PNG/JPG/WebP label die-line."""
    lower = filename.lower()
    ext = "." + lower.rsplit(".", 1)[-1] if "." in lower else ""

    if ext == ".pdf":
        return _parse_pdf_or_ai(data, ext, user_width_mm, user_height_mm)
    if ext == ".ai":
        try:
            return _parse_pdf_or_ai(data, ext, user_width_mm, user_height_mm)
        except Exception as exc:
            raise ValueError(
                "This Adobe Illustrator (.ai) file was saved without PDF Compatibility. "
                "Please re-save in Illustrator with 'Create PDF Compatible File' checked, or export PDF/PNG."
            ) from exc
    if ext == ".svg":
        return _parse_svg(data, user_width_mm, user_height_mm)
    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
        return _parse_raster(data, ext, user_width_mm, user_height_mm, calibration_source_hint)

    # Magic-byte fallback
    if data[:4] == b"%PDF":
        return _parse_pdf_or_ai(data, ".pdf", user_width_mm, user_height_mm)
    return _parse_raster(data, ".png", user_width_mm, user_height_mm, calibration_source_hint)
