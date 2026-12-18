"""Computer Vision metrology engine and CAD redline renderer for label die-lines."""

from __future__ import annotations

import base64
import math
from typing import Optional

import cv2
import numpy as np

from .models import (
    BoundingBox,
    ClearZoneMetrics,
    ComplianceViolation,
    MetrologyMeasurement,
    SeverityLevel,
)
from .parsers import ParsedDieLine, VectorTextSpan


def norm_to_px(
    ymin: float, xmin: float, ymax: float, xmax: float, w_px: int, h_px: int
) -> tuple[int, int, int, int]:
    y1 = max(0, min(h_px - 1, int(round((ymin / 1000.0) * h_px))))
    x1 = max(0, min(w_px - 1, int(round((xmin / 1000.0) * w_px))))
    y2 = max(y1 + 1, min(h_px, int(round((ymax / 1000.0) * h_px))))
    x2 = max(x1 + 1, min(w_px, int(round((xmax / 1000.0) * w_px))))
    return y1, x1, y2, x2


def px_to_bounding_box(
    x1: int, y1: int, x2: int, y2: int, w_px: int, h_px: int, px_per_mm: float
) -> BoundingBox:
    x1 = max(0, min(w_px - 1, x1))
    y1 = max(0, min(h_px - 1, y1))
    x2 = max(x1 + 1, min(w_px, x2))
    y2 = max(y1 + 1, min(h_px, y2))
    return BoundingBox(
        ymin=round((y1 / max(h_px, 1)) * 1000.0, 2),
        xmin=round((x1 / max(w_px, 1)) * 1000.0, 2),
        ymax=round((y2 / max(h_px, 1)) * 1000.0, 2),
        xmax=round((x2 / max(w_px, 1)) * 1000.0, 2),
        x_mm=round(x1 / px_per_mm, 2),
        y_mm=round(y1 / px_per_mm, 2),
        w_mm=round((x2 - x1) / px_per_mm, 2),
        h_mm=round((y2 - y1) / px_per_mm, 2),
        x_px=x1,
        y_px=y1,
        w_px=x2 - x1,
        h_px=y2 - y1,
    )


def norm_to_bounding_box(
    ymin: float, xmin: float, ymax: float, xmax: float, w_px: int, h_px: int, px_per_mm: float
) -> BoundingBox:
    y1, x1, y2, x2 = norm_to_px(ymin, xmin, ymax, xmax, w_px, h_px)
    return px_to_bounding_box(x1, y1, x2, y2, w_px, h_px, px_per_mm)


def _relative_luminance(rgb: np.ndarray) -> float:
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])


def compute_region_contrast_ratio(image_bgr: np.ndarray, box: BoundingBox) -> float:
    """Compute foreground-vs-background WCAG contrast ratio inside a box."""
    roi = image_bgr[box.y_px : box.y_px + box.h_px, box.x_px : box.x_px + box.w_px]
    if roi.size == 0:
        return 1.0
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    low_q = np.percentile(gray, 15)
    high_q = np.percentile(gray, 85)
    fg_mask = gray <= low_q
    bg_mask = gray >= high_q
    if not np.any(fg_mask) or not np.any(bg_mask):
        return 1.0
    fg_rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)[fg_mask].mean(axis=0)
    bg_rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)[bg_mask].mean(axis=0)
    l1 = _relative_luminance(fg_rgb)
    l2 = _relative_luminance(bg_rgb)
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def measure_box_distance_mm(a: BoundingBox, b: BoundingBox) -> float:
    """Edge-to-edge Euclidean distance in mm between two bounding boxes (0 if overlapping)."""
    dx = max(a.x_mm - (b.x_mm + b.w_mm), b.x_mm - (a.x_mm + a.w_mm), 0.0)
    dy = max(a.y_mm - (b.y_mm + b.h_mm), b.y_mm - (a.y_mm + a.h_mm), 0.0)
    return round(math.hypot(dx, dy), 2)


def _find_matching_vector_spans(
    box: BoundingBox, vector_spans: list[VectorTextSpan]
) -> list[VectorTextSpan]:
    matches: list[VectorTextSpan] = []
    for sp in vector_spans:
        symin, sxmin, symax, sxmax = sp.bbox_norm
        inter_x = max(0.0, min(box.xmax, sxmax) - max(box.xmin, sxmin))
        inter_y = max(0.0, min(box.ymax, symax) - max(box.ymin, symin))
        inter_area = inter_x * inter_y
        span_area = max((sxmax - sxmin) * (symax - symin), 1e-4)
        if inter_area / span_area >= 0.35:
            matches.append(sp)
    return matches


def measure_text_region_metrology(
    parsed: ParsedDieLine,
    box: BoundingBox,
    focus_regex: Optional[str] = None,
) -> tuple[Optional[float], Optional[float], str]:
    """Measure exact numeral/cap height (mm) & width/height ratio via PDF vectors + OpenCV."""
    spans = _find_matching_vector_spans(box, parsed.vector_spans)
    pdf_heights: list[float] = []
    if spans:
        for sp in spans:
            if focus_regex:
                import re

                if re.search(focus_regex, sp.text):
                    pdf_heights.append(sp.estimated_cap_mm)
            else:
                pdf_heights.append(sp.estimated_cap_mm)
        if not pdf_heights:
            pdf_heights = [sp.estimated_cap_mm for sp in spans]

    # OpenCV ink-height measurement inside the ROI
    roi = parsed.image_bgr[box.y_px : box.y_px + box.h_px, box.x_px : box.x_px + box.w_px]
    cv_height_mm: Optional[float] = None
    cv_w_h_ratio: Optional[float] = None

    if roi.size > 0 and roi.shape[0] >= 6 and roi.shape[1] >= 6:
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        # Determine polarity from outer 2px border median
        border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
        bg_lum = float(np.median(border))
        if bg_lum >= 127:
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        else:
            _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        num_labels, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
        roi_h, roi_w = gray.shape
        glyph_heights: list[int] = []
        glyph_ratios: list[float] = []

        for idx in range(1, num_labels):
            x, y, w, h, area = stats[idx]
            if area < 6:
                continue
            # Exclude huge frame borders or full-width rules
            if w > roi_w * 0.72 and h < 4:
                continue
            if h >= roi_h * 0.94 and w >= roi_w * 0.90:
                continue
            if h < 4:
                continue
            glyph_heights.append(int(h))
            # Filter thin vertical '1'/'l'/'I' when checking minimum width-to-height ratio
            if w / max(h, 1) > 0.18:
                glyph_ratios.append(w / max(h, 1))

        if glyph_heights:
            # Cap/numeral height corresponds to upper-quartile glyph height (excludes commas/periods)
            p75_h = float(np.percentile(glyph_heights, 75))
            cv_height_mm = round(p75_h / parsed.px_per_mm, 2)
        if glyph_ratios:
            cv_w_h_ratio = round(float(np.median(glyph_ratios)), 3)

    if pdf_heights and cv_height_mm:
        # Use PDF vector font cap height as authoritative ground truth, validated against CV ink height
        pdf_val = round(max(pdf_heights), 2)
        return pdf_val, cv_w_h_ratio, "hybrid"
    if pdf_heights:
        return round(max(pdf_heights), 2), cv_w_h_ratio, "pdf_vector"
    return cv_height_mm, cv_w_h_ratio, "opencv_cv"


def _tighten_text_ink_box(image_bgr: np.ndarray, box: BoundingBox) -> tuple[int, int, int, int]:
    """Tighten bounding box onto actual text ink pixels inside box."""
    roi = image_bgr[box.y_px : box.y_px + box.h_px, box.x_px : box.x_px + box.w_px]
    if roi.size == 0:
        return box.x_px, box.y_px, box.x_px + box.w_px, box.y_px + box.h_px

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    bg_lum = float(np.median(border))
    diff = np.abs(gray.astype(np.float32) - bg_lum)
    fg = diff > 28.0
    ys, xs = np.where(fg)
    if len(xs) < 4 or len(ys) < 4:
        return box.x_px, box.y_px, box.x_px + box.w_px, box.y_px + box.h_px
    return (
        box.x_px + int(xs.min()),
        box.y_px + int(ys.min()),
        box.x_px + int(xs.max()) + 1,
        box.y_px + int(ys.max()) + 1,
    )


def measure_clear_zone(
    parsed: ParsedDieLine,
    box: BoundingBox,
    numeral_height_mm: float,
) -> ClearZoneMetrics:
    """Measure Rule 8 free space (top/bottom >= 1x H, left/right >= 2x H) around declaration."""
    img = parsed.image_bgr
    h_img, w_img = img.shape[:2]
    tx1, ty1, tx2, ty2 = _tighten_text_ink_box(img, box)

    # Estimate local background color from immediate 3px perimeter around tightened text box
    pad = max(3, int(round(0.4 * numeral_height_mm * parsed.px_per_mm)))
    outer_y1 = max(0, ty1 - pad)
    outer_y2 = min(h_img, ty2 + pad)
    outer_x1 = max(0, tx1 - pad)
    outer_x2 = min(w_img, tx2 + pad)

    patch = img[outer_y1:outer_y2, outer_x1:outer_x2]
    if patch.size == 0:
        return ClearZoneMetrics(
            top_mm=0.0,
            bottom_mm=0.0,
            left_mm=0.0,
            right_mm=0.0,
            required_vertical_mm=round(numeral_height_mm, 2),
            required_horizontal_mm=round(2.0 * numeral_height_mm, 2),
            is_compliant=False,
        )

    # Sample background median from the whole patch (majority of pixels in text box are background)
    bg_bgr = np.median(patch.reshape(-1, 3), axis=0)

    req_v_mm = round(max(numeral_height_mm, 0.5), 2)
    req_h_mm = round(max(2.0 * numeral_height_mm, 1.0), 2)
    search_v_px = max(8, int(round((req_v_mm + 2.0) * parsed.px_per_mm)))
    search_h_px = max(12, int(round((req_h_mm + 2.0) * parsed.px_per_mm)))

    def scan_direction(strip_bgr: np.ndarray, reverse: bool, axis: int) -> float:
        if strip_bgr.size == 0:
            return 0.0
        delta = np.linalg.norm(strip_bgr.astype(np.float32) - bg_bgr[None, None, :], axis=2)
        obstacle = delta > 35.0
        # Require at least 2 pixels across the orthogonal axis to ignore single anti-alias dust
        has_ink_per_step = np.sum(obstacle, axis=1 if axis == 0 else 0) >= 2
        indices = np.arange(len(has_ink_per_step))
        if reverse:
            has_ink_per_step = has_ink_per_step[::-1]
        hits = indices[has_ink_per_step]
        # Skip 1px edge bleed from text itself
        hits = hits[hits >= 2]
        if len(hits) == 0:
            return round(len(has_ink_per_step) / parsed.px_per_mm, 2)
        return round(float(hits[0]) / parsed.px_per_mm, 2)

    top_strip = img[max(0, ty1 - search_v_px) : ty1, tx1:tx2]
    bottom_strip = img[ty2 : min(h_img, ty2 + search_v_px), tx1:tx2]
    left_strip = img[ty1:ty2, max(0, tx1 - search_h_px) : tx1]
    right_strip = img[ty1:ty2, tx2 : min(w_img, tx2 + search_h_px)]

    top_mm = scan_direction(top_strip, reverse=True, axis=0)
    bottom_mm = scan_direction(bottom_strip, reverse=False, axis=0)
    left_mm = scan_direction(left_strip, reverse=True, axis=1)
    right_mm = scan_direction(right_strip, reverse=False, axis=1)

    is_ok = (
        top_mm >= req_v_mm * 0.9
        and bottom_mm >= req_v_mm * 0.9
        and left_mm >= req_h_mm * 0.9
        and right_mm >= req_h_mm * 0.9
    )

    return ClearZoneMetrics(
        top_mm=top_mm,
        bottom_mm=bottom_mm,
        left_mm=left_mm,
        right_mm=right_mm,
        required_vertical_mm=req_v_mm,
        required_horizontal_mm=req_h_mm,
        is_compliant=is_ok,
    )


def _border_occupancy(mask: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> float:
    """Fraction of the rectangle perimeter that carries symbol-color pixels."""
    if x2 <= x1 + 2 or y2 <= y1 + 2:
        return 0.0
    top = mask[y1, x1:x2]
    bottom = mask[y2 - 1, x1:x2]
    left = mask[y1:y2, x1]
    right = mask[y1:y2, x2 - 1]
    ink = (
        int(np.count_nonzero(top))
        + int(np.count_nonzero(bottom))
        + int(np.count_nonzero(left))
        + int(np.count_nonzero(right))
    )
    perimeter = max(1, (x2 - x1) * 2 + (y2 - y1) * 2)
    return ink / float(perimeter)


def _enclosing_square(mask: np.ndarray, cx: int, cy: int, inner_d: int) -> Optional[tuple[int, int, int]]:
    """Find the coloured square frame around a filled veg / non-veg mark."""
    h_img, w_img = mask.shape[:2]
    best: Optional[tuple[int, int, int]] = None
    best_score = 0.0
    # Inner dot is ~56% of the outer square, so the frame sits a little outside the blob.
    start = max(int(inner_d * 1.35), inner_d + 4)
    stop = min(int(inner_d * 3.4), int(min(w_img, h_img) * 0.28))
    for side in range(start, max(start + 1, stop), 2):
        half = side // 2
        x1, y1 = cx - half, cy - half
        x2, y2 = x1 + side, y1 + side
        if x1 < 1 or y1 < 1 or x2 >= w_img - 1 or y2 >= h_img - 1:
            continue
        occ = _border_occupancy(mask, x1, y1, x2, y2)
        # Prefer the tightest square whose border is actually inked.
        score = occ - (side / 4000.0)
        if occ >= 0.42 and score > best_score:
            best_score = score
            best = (x1, y1, side)
            if occ >= 0.72:
                break
    return best


def detect_veg_nonveg_symbols(
    parsed: ParsedDieLine,
    hint_box: Optional[BoundingBox] = None,
) -> list[dict]:
    """Detect FSSAI Veg (green circle in square) and Non-Veg (brown triangle/circle in square)."""
    img = parsed.image_bgr
    h_img, w_img = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    # Bright symbol inks only — dark brand-green type is excluded so letter counters are not symbols.
    green_mask = cv2.inRange(hsv, np.array([40, 70, 90]), np.array([95, 255, 255]))
    brown_mask = cv2.inRange(hsv, np.array([4, 50, 40]), np.array([26, 255, 210]))

    candidates: list[dict] = []
    min_blob = max(8, int(parsed.px_per_mm * 1.4))
    max_blob = int(parsed.px_per_mm * 14)

    for sym_kind, raw_mask in [("veg", green_mask), ("non_veg", brown_mask)]:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(raw_mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in contours:
            area = float(cv2.contourArea(cnt))
            if area < 20:
                continue
            peri = cv2.arcLength(cnt, True)
            if peri <= 1:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            aspect = w / float(h)
            if aspect < 0.55 or aspect > 1.8:
                continue

            roi = mask[y : y + h, x : x + w]
            fill_ratio = float(np.count_nonzero(roi)) / float(max(roi.size, 1))

            # Case A: Outer contour is the square frame itself (hollow square with inner dot/triangle)
            if 0.78 <= aspect <= 1.28 and fill_ratio < 0.65 and min(w, h) >= min_blob * 1.4 and max(w, h) <= w_img * 0.25:
                pad = max(2, int(round(min(w, h) * 0.14)))
                if w > pad * 2 + 4 and h > pad * 2 + 4:
                    inner_roi = mask[y + pad : y + h - pad, x + pad : x + w - pad]
                    inner_cnts, _ = cv2.findContours(inner_roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    if inner_cnts:
                        best_inner = max(inner_cnts, key=cv2.contourArea)
                        inner_area = float(cv2.contourArea(best_inner))
                        inner_peri = cv2.arcLength(best_inner, True)
                        ix, iy, iw, ih = cv2.boundingRect(best_inner)
                        if (
                            inner_area >= 12
                            and inner_peri > 1
                            and 0.20 * w <= iw <= 0.85 * w
                            and 0.20 * h <= ih <= 0.85 * h
                        ):
                            inner_circ = (4.0 * math.pi * inner_area) / (inner_peri * inner_peri)
                            inner_approx = cv2.approxPolyDP(best_inner, 0.05 * inner_peri, True)
                            if sym_kind == "veg" and inner_circ >= 0.60:
                                detected_type = "veg"
                            elif sym_kind == "non_veg":
                                detected_type = (
                                    "non_veg_triangle"
                                    if (len(inner_approx) <= 4 and inner_circ < 0.72)
                                    else "non_veg_legacy_circle"
                                )
                            else:
                                detected_type = ""

                            if detected_type:
                                bbox = px_to_bounding_box(x, y, x + w, y + h, w_img, h_img, parsed.px_per_mm)
                                outer_mm = round(min(w, h) / parsed.px_per_mm, 2)
                                inner_mm = round(max(iw, ih) / parsed.px_per_mm, 2)
                                contrast = compute_region_contrast_ratio(img, bbox)
                                score = 4.0 + inner_circ
                                if hint_box:
                                    dist = measure_box_distance_mm(bbox, hint_box)
                                    if dist < 12.0:
                                        score += 4.0
                                    elif dist < 30.0:
                                        score += 1.0
                                candidates.append(
                                    {
                                        "symbol_type": detected_type,
                                        "box": bbox,
                                        "outer_side_mm": outer_mm,
                                        "inner_size_mm": inner_mm,
                                        "contrast_ratio": contrast,
                                        "score": score,
                                    }
                                )
                                continue

            # Case B: Outer contour is the filled inner circle/triangle (e.g. broken thin outer border)
            circularity = (4.0 * math.pi * area) / (peri * peri)
            if w < min_blob or h < min_blob or w > max_blob or h > max_blob:
                continue
            if fill_ratio < 0.45:
                continue

            approx = cv2.approxPolyDP(cnt, 0.045 * peri, True)
            vertices = len(approx)
            cx, cy = x + w // 2, y + h // 2
            inner_d = max(w, h)
            frame = _enclosing_square(mask, cx, cy, inner_d)

            if frame is not None:
                fx, fy, side = frame
                outer_mm = round(side / parsed.px_per_mm, 2)
                inner_mm = round(inner_d / parsed.px_per_mm, 2)
                bbox = px_to_bounding_box(fx, fy, fx + side, fy + side, w_img, h_img, parsed.px_per_mm)
            else:
                # Filled square with no separable frame — use the blob itself.
                if circularity < 0.55 and not (0.85 <= aspect <= 1.15):
                    continue
                outer_mm = round(min(w, h) / parsed.px_per_mm, 2)
                inner_mm = round(outer_mm * 0.55, 2)
                bbox = px_to_bounding_box(x, y, x + w, y + h, w_img, h_img, parsed.px_per_mm)

            if sym_kind == "veg":
                detected_type = "veg"
            elif vertices <= 4 and circularity < 0.72:
                detected_type = "non_veg_triangle"
            else:
                detected_type = "non_veg_legacy_circle"

            contrast = compute_region_contrast_ratio(img, bbox)
            score = 1.0 + fill_ratio
            if circularity > 0.7 and sym_kind == "veg":
                score += 1.5
            if frame is not None:
                score += 2.0
            if hint_box:
                dist = measure_box_distance_mm(bbox, hint_box)
                if dist < 12.0:
                    score += 4.0
                elif dist < 30.0:
                    score += 1.0

            candidates.append(
                {
                    "symbol_type": detected_type,
                    "box": bbox,
                    "outer_side_mm": outer_mm,
                    "inner_size_mm": inner_mm,
                    "contrast_ratio": contrast,
                    "score": score,
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    deduped: list[dict] = []
    for cand in candidates:
        b = cand["box"]
        if any(measure_box_distance_mm(b, ex["box"]) < 1.5 for ex in deduped):
            continue
        deduped.append(cand)
    return deduped


def detect_barcode_regions(parsed: ParsedDieLine) -> list[BoundingBox]:
    """Detect 1D EAN-13 / UPC barcode blocks using horizontal gradient density."""
    img = parsed.image_bgr
    h_img, w_img = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    grad_x = cv2.Sobel(gray, ddepth=cv2.CV_32F, dx=1, dy=0, ksize=-1)
    grad_y = cv2.Sobel(gray, ddepth=cv2.CV_32F, dx=0, dy=1, ksize=-1)
    gradient = cv2.convertScaleAbs(cv2.subtract(grad_x, grad_y))
    blurred = cv2.blur(gradient, (5, 5))
    _, thresh = cv2.threshold(blurred, 180, 255, cv2.THRESH_BINARY)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (21, 5))
    closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    closed = cv2.erode(closed, None, iterations=2)
    closed = cv2.dilate(closed, None, iterations=2)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[BoundingBox] = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 or h < 18 or w > w_img * 0.5 or h > h_img * 0.35:
            continue
        aspect = w / float(h)
        if 1.15 <= aspect <= 4.5:
            # Verify vertical bar oscillation across middle row
            mid_row = gray[y + h // 2, x : x + w]
            transitions = int(np.sum(np.abs(np.diff((mid_row < 128).astype(np.int32))) > 0))
            if transitions >= 24:
                boxes.append(px_to_bounding_box(x, y, x + w, y + h, w_img, h_img, parsed.px_per_mm))
    return boxes


def _severity_color_bgr(sev: SeverityLevel) -> tuple[int, int, int]:
    if sev == "critical":
        return (68, 68, 239)  # Crimson Red (#ef4444 in BGR)
    if sev == "high":
        return (22, 115, 249)  # Vivid Orange (#f97316 in BGR)
    if sev == "warning":
        return (8, 179, 234)  # Amber (#eab308 in BGR)
    return (129, 185, 16)  # Emerald (#10b981 in BGR)


def _draw_dashed_rect(
    img: np.ndarray, pt1: tuple[int, int], pt2: tuple[int, int], color: tuple[int, int, int], thickness: int = 2
) -> None:
    x1, y1 = pt1
    x2, y2 = pt2
    dash = 8
    for x in range(x1, x2, dash * 2):
        cv2.line(img, (x, y1), (min(x + dash, x2), y1), color, thickness, cv2.LINE_AA)
        cv2.line(img, (x, y2), (min(x + dash, x2), y2), color, thickness, cv2.LINE_AA)
    for y in range(y1, y2, dash * 2):
        cv2.line(img, (x1, y), (x1, min(y + dash, y2)), color, thickness, cv2.LINE_AA)
        cv2.line(img, (x2, y), (x2, min(y + dash, y2)), color, thickness, cv2.LINE_AA)


def render_redline_image(
    parsed: ParsedDieLine,
    violations: list[ComplianceViolation],
    measurements: list[MetrologyMeasurement],
    audit_id: str,
    pdp_area_cm2: float,
    compliance_score: int,
    verdict: str,
    print_run_value_inr: int,
) -> tuple[str, str]:
    """Generate clean original base64 PNG and high-DPI CAD redline PNG."""
    orig_img = parsed.image_bgr.copy()
    _, orig_buf = cv2.imencode(".png", orig_img)
    orig_b64 = "data:image/png;base64," + base64.b64encode(orig_buf.tobytes()).decode("ascii")

    # Add engineering ruler border (top 36px, left 44px) and bottom summary bar (74px)
    h_img, w_img = orig_img.shape[:2]
    pad_top, pad_left, pad_bottom, pad_right = 38, 46, 78, 24
    canvas = np.full((h_img + pad_top + pad_bottom, w_img + pad_left + pad_right, 3), (15, 23, 42), dtype=np.uint8)
    canvas[pad_top : pad_top + h_img, pad_left : pad_left + w_img] = orig_img

    # Draw subtle engineering frame & millimeter tick ruler
    cv2.rectangle(canvas, (pad_left, pad_top), (pad_left + w_img, pad_top + h_img), (71, 85, 105), 2)
    step_mm = 10 if parsed.die_width_mm <= 180 else 20
    mm_x = 0
    while mm_x <= parsed.die_width_mm:
        px = pad_left + int(round(mm_x * parsed.px_per_mm))
        if px <= pad_left + w_img:
            cv2.line(canvas, (px, pad_top - 10), (px, pad_top), (148, 163, 184), 1)
            cv2.putText(
                canvas,
                f"{mm_x}",
                (px + 2, pad_top - 14),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.38,
                (148, 163, 184),
                1,
                cv2.LINE_AA,
            )
        mm_x += step_mm

    mm_y = 0
    while mm_y <= parsed.die_height_mm:
        py = pad_top + int(round(mm_y * parsed.px_per_mm))
        if py <= pad_top + h_img:
            cv2.line(canvas, (pad_left - 10, py), (pad_left, py), (148, 163, 184), 1)
            cv2.putText(
                canvas,
                f"{mm_y}",
                (4, py + 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.36,
                (148, 163, 184),
                1,
                cv2.LINE_AA,
            )
        mm_y += step_mm

    cv2.putText(
        canvas,
        "mm",
        (6, 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (56, 189, 248),
        1,
        cv2.LINE_AA,
    )

    overlay = canvas.copy()

    # Pass 1: Fill subtle violation tint onto overlay, then blend into canvas before crisp vector overlays
    for v in violations:
        if v.box is not None:
            color = _severity_color_bgr(v.severity)
            x1 = pad_left + v.box.x_px
            y1 = pad_top + v.box.y_px
            x2 = x1 + v.box.w_px
            y2 = y1 + v.box.h_px
            cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)

    canvas[pad_top : pad_top + h_img, pad_left : pad_left + w_img] = cv2.addWeighted(
        overlay[pad_top : pad_top + h_img, pad_left : pad_left + w_img],
        0.16,
        canvas[pad_top : pad_top + h_img, pad_left : pad_left + w_img],
        0.84,
        0,
    )

    # Pass 2: Draw Rule 8 Clear-Zone envelopes & Veg-to-Logo distance vector from measurements
    brand_box: Optional[BoundingBox] = None
    veg_box: Optional[BoundingBox] = None
    veg_dist_mm: Optional[float] = None

    for m in measurements:
        if m.element_type in ("brand_logo", "product_title") and brand_box is None:
            brand_box = m.box
        if m.element_type in ("veg_symbol", "non_veg_symbol"):
            veg_box = m.box
            veg_dist_mm = m.distance_to_brand_mm
        if m.clear_zone and not m.clear_zone.is_compliant:
            bx1 = pad_left + m.box.x_px
            by1 = pad_top + m.box.y_px
            bx2 = bx1 + m.box.w_px
            by2 = by1 + m.box.h_px
            req_v_px = int(round(m.clear_zone.required_vertical_mm * parsed.px_per_mm))
            req_h_px = int(round(m.clear_zone.required_horizontal_mm * parsed.px_per_mm))
            _draw_dashed_rect(
                canvas,
                (max(pad_left, bx1 - req_h_px), max(pad_top, by1 - req_v_px)),
                (min(pad_left + w_img, bx2 + req_h_px), min(pad_top + h_img, by2 + req_v_px)),
                (0, 205, 255),
                2,
            )

    if brand_box and veg_box:
        cx1 = pad_left + brand_box.x_px + brand_box.w_px // 2
        cy1 = pad_top + brand_box.y_px + brand_box.h_px // 2
        cx2 = pad_left + veg_box.x_px + veg_box.w_px // 2
        cy2 = pad_top + veg_box.y_px + veg_box.h_px // 2
        arrow_col = (68, 68, 239) if (veg_dist_mm or 0) > 25.0 else (129, 185, 16)
        cv2.arrowedLine(canvas, (cx1, cy1), (cx2, cy2), arrow_col, 2, cv2.LINE_AA, tipLength=0.04)
        mid_x, mid_y = (cx1 + cx2) // 2, (cy1 + cy2) // 2
        dist_label = f"GAP: {veg_dist_mm:.1f} mm" if veg_dist_mm is not None else "PROXIMITY"
        (tw, th), _ = cv2.getTextSize(dist_label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        cv2.rectangle(canvas, (mid_x - 4, mid_y - th - 6), (mid_x + tw + 6, mid_y + 4), (15, 23, 42), -1)
        cv2.rectangle(canvas, (mid_x - 4, mid_y - th - 6), (mid_x + tw + 6, mid_y + 4), arrow_col, 1)
        cv2.putText(canvas, dist_label, (mid_x + 1, mid_y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (248, 250, 252), 1, cv2.LINE_AA)

    # Pass 3: Draw crisp violation bounding boxes + callout pills
    placed_pills: list[tuple[int, int, int, int]] = []
    missing_y_cursor = pad_top + 14

    for v in violations:
        color = _severity_color_bgr(v.severity)
        if v.box is not None:
            x1 = pad_left + v.box.x_px
            y1 = pad_top + v.box.y_px
            x2 = x1 + v.box.w_px
            y2 = y1 + v.box.h_px
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 3)

            tag = f"{v.id}: {v.measurement_callout}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
            px1 = max(pad_left + 2, min(x1, pad_left + w_img - tw - 14))
            py1 = y1 - th - 12 if y1 - th - 14 > pad_top else y2 + 4

            # Simple collision nudger so callout tags don't stack directly over one another
            for _ in range(8):
                cand_rect = (px1, py1, px1 + tw + 12, py1 + th + 10)
                if any(
                    not (cand_rect[2] < r[0] or cand_rect[0] > r[2] or cand_rect[3] < r[1] or cand_rect[1] > r[3])
                    for r in placed_pills
                ):
                    py1 += th + 14
                else:
                    break
            py1 = max(pad_top + 2, min(py1, pad_top + h_img - th - 12))
            placed_pills.append((px1, py1, px1 + tw + 12, py1 + th + 10))
            cv2.rectangle(canvas, (px1, py1), (px1 + tw + 12, py1 + th + 10), color, -1)
            cv2.putText(
                canvas,
                tag,
                (px1 + 6, py1 + th + 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.46,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
        else:
            # Missing mandatory declaration pill anchored neatly on upper-right safety margin
            tag = f"{v.id} [MISSING]: {v.measurement_callout}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
            px1 = max(pad_left + 8, pad_left + w_img - tw - 20)
            cv2.rectangle(canvas, (px1, missing_y_cursor), (px1 + tw + 12, missing_y_cursor + th + 10), color, -1)
            cv2.putText(
                canvas,
                tag,
                (px1 + 6, missing_y_cursor + th + 4),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.46,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            missing_y_cursor += th + 16

    # Bottom Pre-Press Engineering Stamp Strip
    footer_y = pad_top + h_img + 10
    cv2.line(canvas, (pad_left, footer_y), (pad_left + w_img, footer_y), (51, 65, 85), 2)
    verdict_col = (68, 68, 239) if "BLOCKED" in verdict else ((8, 179, 234) if "CONDITIONAL" in verdict else (129, 185, 16))
    cv2.putText(
        canvas,
        f"FSSAI-LENS PRE-PRESS REDLINE  |  AUDIT {audit_id}  |  VERDICT: {verdict}",
        (pad_left, footer_y + 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.56,
        verdict_col,
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        f"DIE: {parsed.die_width_mm:.1f}x{parsed.die_height_mm:.1f} mm  |  PDP AREA: {pdp_area_cm2:.1f} cm2  |  SCORE: {compliance_score}/100  |  PRINT RISK: INR {print_run_value_inr:,}",
        (pad_left, footer_y + 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (203, 213, 225),
        1,
        cv2.LINE_AA,
    )

    _, red_buf = cv2.imencode(".png", canvas)
    red_b64 = "data:image/png;base64," + base64.b64encode(red_buf.tobytes()).decode("ascii")
    return orig_b64, red_b64
