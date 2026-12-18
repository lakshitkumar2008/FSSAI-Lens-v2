import React, { useMemo, useState } from 'react';
import {
  Crosshair,
  Download,
  Eye,
  FileCheck2,
  Layers,
  Maximize2,
  Ruler,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { AuditReport, ComplianceViolation, SeverityLevel } from '../types';

interface RedlineCanvasProps {
  report: AuditReport;
  selectedViolationId: string | null;
  onSelectViolation: (id: string | null) => void;
  onExportPdf: () => void;
  exportingPdf: boolean;
  onCalibrateWidthMm?: (newDieWidthMm: number) => void;
  onOpenViolationDetails?: (id: string) => void;
}

type ViewMode = 'interactive' | 'proof_png' | 'original';

function severityStroke(sev: SeverityLevel): string {
  if (sev === 'critical') return '#ef4444';
  if (sev === 'high') return '#f97316';
  if (sev === 'warning') return '#eab308';
  return '#10b981';
}

export const RedlineCanvas: React.FC<RedlineCanvasProps> = ({
  report,
  selectedViolationId,
  onSelectViolation,
  onExportPdf,
  exportingPdf,
  onCalibrateWidthMm,
  onOpenViolationDetails,
}) => {
  const [viewMode, setViewMode] = useState<ViewMode>('interactive');
  const [zoom, setZoom] = useState<number>(1);
  const [showClearZones, setShowClearZones] = useState(true);
  const [showProximityLine, setShowProximityLine] = useState(true);
  const [showPassed, setShowPassed] = useState(false);

  // 2-Point On-Canvas Ruler Calibration
  const [rulerMode, setRulerMode] = useState(false);
  const [ptA, setPtA] = useState<{ x: number; y: number } | null>(null);
  const [ptB, setPtB] = useState<{ x: number; y: number } | null>(null);
  const [knownMm, setKnownMm] = useState<string>('160');

  const wPx = report.dimensions.image_width_px;
  const hPx = report.dimensions.image_height_px;

  const brandBox = useMemo(() => {
    const found = report.measurements.find(
      (m) => m.element_type === 'brand_logo' || m.element_type === 'product_title'
    );
    return found?.box ?? null;
  }, [report.measurements]);

  const vegMeasurement = useMemo(
    () =>
      report.measurements.find(
        (m) => m.element_type === 'veg_symbol' || m.element_type === 'non_veg_symbol'
      ) ?? null,
    [report.measurements]
  );

  const visibleBoxes = useMemo(() => {
    const list: ComplianceViolation[] = [...report.violations];
    if (showPassed) {
      list.push(...report.passed_checks);
    }
    return list;
  }, [report.violations, report.passed_checks, showPassed]);

  const selectedViolation = useMemo(
    () =>
      report.violations.find((v) => v.id === selectedViolationId) ??
      report.passed_checks.find((v) => v.id === selectedViolationId) ??
      null,
    [report.violations, report.passed_checks, selectedViolationId]
  );

  const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!rulerMode) return;
    const svg = e.currentTarget;
    const rect = svg.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * wPx;
    const y = ((e.clientY - rect.top) / rect.height) * hPx;
    if (!ptA || (ptA && ptB)) {
      setPtA({ x, y });
      setPtB(null);
    } else {
      setPtB({ x, y });
    }
  };

  const applyRulerCalibration = () => {
    if (!ptA || !ptB || !onCalibrateWidthMm) return;
    const distPx = Math.hypot(ptB.x - ptA.x, ptB.y - ptA.y);
    const mmVal = parseFloat(knownMm);
    if (distPx < 5 || !Number.isFinite(mmVal) || mmVal <= 0) return;
    const newPxPerMm = distPx / mmVal;
    const newDieWidthMm = Math.round((wPx / newPxPerMm) * 100) / 100;
    setRulerMode(false);
    setPtA(null);
    setPtB(null);
    onCalibrateWidthMm(newDieWidthMm);
  };

  const handleDownloadRedlinePng = () => {
    const link = document.createElement('a');
    link.href = report.redline_image_b64;
    link.download = `FSSAI-Lens-Redline-${report.audit_id}.png`;
    link.click();
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950/90 shadow-2xl">
      {/* Canvas Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900/90 px-3 py-2">
        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setViewMode('interactive')}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
              viewMode === 'interactive'
                ? 'bg-rose-500/20 text-rose-300 ring-1 ring-rose-500/40'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" />
            Interactive Redline
          </button>
          <button
            type="button"
            onClick={() => setViewMode('proof_png')}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
              viewMode === 'proof_png'
                ? 'bg-sky-500/20 text-sky-300 ring-1 ring-sky-500/40'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Factory Proof PNG
          </button>
          <button
            type="button"
            onClick={() => setViewMode('original')}
            className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition ${
              viewMode === 'original'
                ? 'bg-slate-800 text-slate-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Eye className="h-3.5 w-3.5" />
            Original
          </button>
        </div>

        {/* Layer Toggles & Ruler */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {viewMode === 'interactive' && (
            <>
              <button
                type="button"
                onClick={() => setShowClearZones((v) => !v)}
                className={`rounded-md border px-2 py-1 font-mono text-[11px] transition ${
                  showClearZones
                    ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300'
                    : 'border-slate-800 bg-slate-900 text-slate-400'
                }`}
              >
                Rule-8 ClearZone
              </button>
              <button
                type="button"
                onClick={() => setShowProximityLine((v) => !v)}
                className={`rounded-md border px-2 py-1 font-mono text-[11px] transition ${
                  showProximityLine
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    : 'border-slate-800 bg-slate-900 text-slate-400'
                }`}
              >
                Veg-Logo Gap
              </button>
              <button
                type="button"
                onClick={() => setShowPassed((v) => !v)}
                className={`rounded-md border px-2 py-1 font-mono text-[11px] transition ${
                  showPassed
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    : 'border-slate-800 bg-slate-900 text-slate-400'
                }`}
              >
                Passed ({report.passed_checks.length})
              </button>
            </>
          )}

          {onCalibrateWidthMm && (
            <button
              type="button"
              onClick={() => {
                setViewMode('interactive');
                setRulerMode((r) => !r);
                setPtA(null);
                setPtB(null);
              }}
              className={`flex items-center gap-1 rounded-md border px-2 py-1 font-mono text-[11px] transition ${
                rulerMode
                  ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                  : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-600'
              }`}
              title="Click two points on artwork to calibrate pixel-to-millimeter scale"
            >
              <Ruler className="h-3 w-3" />
              {rulerMode ? 'Cancel Ruler' : '2-Pt Calibrate'}
            </button>
          )}

          <div className="flex items-center rounded-md border border-slate-800 bg-slate-900">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))}
              className="p-1.5 text-slate-400 hover:text-slate-100"
              title="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="min-w-[44px] text-center font-mono text-[11px] text-slate-300">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(2.75, +(z + 0.25).toFixed(2)))}
              className="p-1.5 text-slate-400 hover:text-slate-100"
              title="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setZoom(1)}
              className="border-l border-slate-800 p-1.5 text-slate-400 hover:text-slate-100"
              title="Reset zoom"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <button
            type="button"
            onClick={handleDownloadRedlinePng}
            className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-500 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5 text-sky-400" />
            Redline PNG
          </button>

          <button
            type="button"
            onClick={onExportPdf}
            disabled={exportingPdf}
            className="flex items-center gap-1 rounded-md bg-rose-600 px-2.5 py-1.5 text-xs font-semibold text-white transition hover:bg-rose-500 disabled:opacity-50"
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            {exportingPdf ? 'Generating...' : 'Audit PDF'}
          </button>
        </div>
      </div>

      {/* Interactive Ruler Calibration Banner */}
      {rulerMode && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-500/30 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
          <span>
            {!ptA
              ? 'Step 1: Click the first reference point on the label die-line (e.g., left trim edge or barcode left).'
              : !ptB
              ? 'Step 2: Click the second reference point across the known width.'
              : `Measured ${Math.round(Math.hypot(ptB.x - ptA.x, ptB.y - ptA.y))} px span. Enter real-world mm:`}
          </span>
          {ptA && ptB && (
            <div className="flex items-center gap-2">
              <input
                type="number"
                value={knownMm}
                onChange={(e) => setKnownMm(e.target.value)}
                className="w-20 rounded border border-amber-500/50 bg-slate-950 px-2 py-1 font-mono text-xs text-white"
                min={5}
                step={0.5}
              />
              <span className="font-mono text-amber-300">mm</span>
              <button
                type="button"
                onClick={applyRulerCalibration}
                className="rounded bg-amber-500 px-2.5 py-1 font-semibold text-slate-950 hover:bg-amber-400"
              >
                Re-Audit Scale
              </button>
            </div>
          )}
        </div>
      )}

      {/* Main CAD Viewport */}
      <div className="cad-grid-bg relative flex-1 overflow-auto p-5">
        <div
          className="mx-auto flex items-center justify-center transition-transform duration-150"
          style={{
            width: `${Math.round(zoom * 100)}%`,
            minWidth: '100%',
          }}
        >
          {viewMode === 'proof_png' ? (
            <img
              src={report.redline_image_b64}
              alt="Annotated FSSAI-Lens Redline Proof"
              className="max-h-[70vh] w-auto rounded-lg border border-slate-700 shadow-2xl"
            />
          ) : viewMode === 'original' ? (
            <img
              src={report.original_image_b64}
              alt="Original Packaging Die-Line"
              className="max-h-[70vh] w-auto rounded-lg border border-slate-700 shadow-2xl"
            />
          ) : (
            <div className="relative inline-block rounded-lg border border-slate-700/80 bg-slate-900 shadow-2xl">
              <img
                src={report.original_image_b64}
                alt="Packaging Die-Line Base"
                className="block max-h-[68vh] w-auto select-none rounded-lg"
                draggable={false}
              />
              <svg
                viewBox={`0 0 ${wPx} ${hPx}`}
                onClick={handleSvgClick}
                className={`absolute inset-0 h-full w-full rounded-lg ${
                  rulerMode ? 'cursor-crosshair' : 'cursor-default'
                }`}
              >
                <defs>
                  <marker
                    id="veg-arrow"
                    markerWidth="8"
                    markerHeight="8"
                    refX="6"
                    refY="3"
                    orient="auto"
                  >
                    <path d="M0,0 L0,6 L7,3 z" fill="#f43f5e" />
                  </marker>
                </defs>

                {/* Rule 8 Clear Zone Dashed Envelopes */}
                {showClearZones &&
                  report.measurements.map((m, idx) => {
                    if (!m.clear_zone || m.clear_zone.is_compliant) return null;
                    const reqV = m.clear_zone.required_vertical_mm * report.dimensions.px_per_mm;
                    const reqH = m.clear_zone.required_horizontal_mm * report.dimensions.px_per_mm;
                    const x = Math.max(0, m.box.x_px - reqH);
                    const y = Math.max(0, m.box.y_px - reqV);
                    const rw = Math.min(wPx - x, m.box.w_px + reqH * 2);
                    const rh = Math.min(hPx - y, m.box.h_px + reqV * 2);
                    return (
                      <rect
                        key={`cz-${idx}`}
                        x={x}
                        y={y}
                        width={rw}
                        height={rh}
                        fill="none"
                        stroke="#22d3ee"
                        strokeWidth={Math.max(2, wPx * 0.002)}
                        strokeDasharray="10 6"
                      />
                    );
                  })}

                {/* Veg-to-Brand Proximity Vector */}
                {showProximityLine && brandBox && vegMeasurement && (
                  <g>
                    <line
                      x1={brandBox.x_px + brandBox.w_px / 2}
                      y1={brandBox.y_px + brandBox.h_px / 2}
                      x2={vegMeasurement.box.x_px + vegMeasurement.box.w_px / 2}
                      y2={vegMeasurement.box.y_px + vegMeasurement.box.h_px / 2}
                      stroke={
                        (vegMeasurement.distance_to_brand_mm ?? 0) > 25 ? '#f43f5e' : '#10b981'
                      }
                      strokeWidth={Math.max(2.5, wPx * 0.0022)}
                      strokeDasharray="8 5"
                      markerEnd="url(#veg-arrow)"
                    />
                    {vegMeasurement.distance_to_brand_mm !== null && (
                      <g
                        transform={`translate(${
                          (brandBox.x_px +
                            brandBox.w_px / 2 +
                            vegMeasurement.box.x_px +
                            vegMeasurement.box.w_px / 2) /
                          2
                        }, ${
                          (brandBox.y_px +
                            brandBox.h_px / 2 +
                            vegMeasurement.box.y_px +
                            vegMeasurement.box.h_px / 2) /
                          2
                        })`}
                      >
                        <rect
                          x={-54}
                          y={-15}
                          width={108}
                          height={24}
                          rx={5}
                          fill="#0f172a"
                          stroke={
                            vegMeasurement.distance_to_brand_mm > 25 ? '#f43f5e' : '#10b981'
                          }
                          strokeWidth={1.5}
                        />
                        <text
                          x={0}
                          y={1}
                          textAnchor="middle"
                          fill="#f8fafc"
                          fontSize={Math.max(12, wPx * 0.011)}
                          fontFamily="JetBrains Mono, monospace"
                          fontWeight="700"
                        >
                          {vegMeasurement.distance_to_brand_mm.toFixed(1)} mm
                        </text>
                      </g>
                    )}
                  </g>
                )}

                {/* Interactive Violation Bounding Boxes */}
                {visibleBoxes.map((v) => {
                  if (!v.box) return null;
                  const stroke = severityStroke(v.severity);
                  const isSel = selectedViolationId === v.id;
                  const strokeW = isSel ? Math.max(4.5, wPx * 0.004) : Math.max(2.5, wPx * 0.0024);
                  const pillFontSize = Math.max(11, Math.round(wPx * 0.0115));
                  const pillText = `${v.id}: ${v.measurement_callout}`;
                  const pillW = Math.min(wPx * 0.45, pillText.length * pillFontSize * 0.62 + 16);
                  const pillH = pillFontSize + 10;
                  const pillX = Math.max(4, Math.min(v.box.x_px, wPx - pillW - 4));
                  const pillY =
                    v.box.y_px - pillH - 4 > 4 ? v.box.y_px - pillH - 4 : v.box.y_px + v.box.h_px + 4;

                  return (
                    <g
                      key={v.id}
                      onClick={(e) => {
                        if (rulerMode) return;
                        e.stopPropagation();
                        onSelectViolation(isSel ? null : v.id);
                      }}
                      className="cursor-pointer"
                    >
                      <rect
                        x={v.box.x_px}
                        y={v.box.y_px}
                        width={v.box.w_px}
                        height={v.box.h_px}
                        fill={stroke}
                        fillOpacity={isSel ? 0.28 : 0.13}
                        stroke={stroke}
                        strokeWidth={strokeW}
                      />
                      <rect
                        x={pillX}
                        y={pillY}
                        width={pillW}
                        height={pillH}
                        rx={4}
                        fill={stroke}
                      />
                      <text
                        x={pillX + 7}
                        y={pillY + pillFontSize + 2}
                        fill="#ffffff"
                        fontSize={pillFontSize}
                        fontFamily="JetBrains Mono, monospace"
                        fontWeight="700"
                      >
                        {pillText}
                      </text>
                    </g>
                  );
                })}

                {/* Ruler Overlay */}
                {rulerMode && ptA && (
                  <g>
                    <circle cx={ptA.x} cy={ptA.y} r={6} fill="#f59e0b" stroke="#0f172a" strokeWidth={2} />
                    {ptB && (
                      <>
                        <line
                          x1={ptA.x}
                          y1={ptA.y}
                          x2={ptB.x}
                          y2={ptB.y}
                          stroke="#f59e0b"
                          strokeWidth={3}
                          strokeDasharray="6 4"
                        />
                        <circle
                          cx={ptB.x}
                          cy={ptB.y}
                          r={6}
                          fill="#f59e0b"
                          stroke="#0f172a"
                          strokeWidth={2}
                        />
                      </>
                    )}
                  </g>
                )}
              </svg>
            </div>
          )}
        </div>
      </div>

      {/* Selected Callout Quick Summary Bar */}
      {selectedViolation && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-900/95 px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="rounded bg-rose-500/20 px-2 py-0.5 font-mono font-bold text-rose-300">
              {selectedViolation.id}
            </span>
            <span className="font-semibold text-white">{selectedViolation.title}</span>
            <span className="font-mono text-slate-400">
              Measured: <strong className="text-rose-300">{selectedViolation.measured_value}</strong> ·
              Req: <strong className="text-emerald-300">{selectedViolation.required_value}</strong>
            </span>
          </div>
          {onOpenViolationDetails && (
            <button
              type="button"
              onClick={() => onOpenViolationDetails(selectedViolation.id)}
              className="rounded-lg bg-slate-800 px-3 py-1.5 font-semibold text-sky-300 transition hover:bg-slate-700"
            >
              See Fix Instructions →
            </button>
          )}
        </div>
      )}

      {/* Bottom Die-Line Telemetry Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-900/90 px-3 py-2 font-mono text-[11px] text-slate-400">
        <div className="flex flex-wrap items-center gap-4">
          <span>
            DIE: <strong className="text-slate-200">{report.dimensions.die_width_mm} × {report.dimensions.die_height_mm} mm</strong>
          </span>
          <span>
            PDP: <strong className="text-sky-300">{report.dimensions.pdp_area_cm2} cm²</strong> ({report.dimensions.pdp_tier_label})
          </span>
          <span>
            SCALE: <strong className="text-slate-200">{report.dimensions.px_per_mm.toFixed(2)} px/mm</strong> ({report.dimensions.calibration_source})
          </span>
        </div>
        {report.dimensions.dieline_layers_detected.length > 0 && (
          <div className="flex items-center gap-1.5">
            <span className="text-fuchsia-400">DIE LAYERS:</span>
            <span className="text-slate-200">
              {report.dimensions.dieline_layers_detected.join(' · ')}
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
