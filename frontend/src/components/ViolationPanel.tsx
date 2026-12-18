import React, { useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Crosshair,
  FileText,
  Scale,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import type { AuditReport, ComplianceViolation, SeverityLevel } from '../types';

interface ViolationPanelProps {
  report: AuditReport;
  selectedViolationId: string | null;
  onSelectViolation: (id: string | null) => void;
  onLocateOnRedline?: (id: string) => void;
}

type InspectorTab = 'violations' | 'metrology' | 'declarations' | 'passed';

function severityBadge(sev: SeverityLevel): { bg: string; label: string } {
  if (sev === 'critical') return { bg: 'bg-rose-500/20 text-rose-300 border-rose-500/40', label: 'CRITICAL' };
  if (sev === 'high') return { bg: 'bg-orange-500/20 text-orange-300 border-orange-500/40', label: 'HIGH' };
  if (sev === 'warning') return { bg: 'bg-amber-500/20 text-amber-300 border-amber-500/40', label: 'WARNING' };
  return { bg: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40', label: 'PASS' };
}

export const ViolationPanel: React.FC<ViolationPanelProps> = ({
  report,
  selectedViolationId,
  onSelectViolation,
  onLocateOnRedline,
}) => {
  const [tab, setTab] = useState<InspectorTab>('violations');

  const renderViolationCard = (v: ComplianceViolation) => {
    const badge = severityBadge(v.severity);
    const isSel = selectedViolationId === v.id;

    return (
      <div
        key={v.id}
        onClick={() => onSelectViolation(isSel ? null : v.id)}
        className={`cursor-pointer rounded-xl border p-3.5 transition ${
          isSel
            ? 'border-rose-400 bg-rose-950/25 shadow-lg shadow-rose-950/30'
            : 'border-slate-800 bg-slate-900/70 hover:border-slate-700 hover:bg-slate-900'
        }`}
      >
        <div className="mb-2 flex items-start justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] font-bold text-slate-100">
              {v.id}
            </span>
            <span className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${badge.bg}`}>
              {badge.label}
            </span>
            {!v.box && v.severity !== 'pass' && (
              <span className="rounded bg-slate-800/80 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                ABSENT ON LABEL
              </span>
            )}
          </div>
          <span className="font-mono text-[10px] text-slate-500">{v.code}</span>
        </div>

        <h4 className="text-sm font-semibold text-slate-100">{v.title}</h4>
        <div className="mt-1 flex items-center gap-1.5 text-[11px] text-sky-300/90">
          <Scale className="h-3.5 w-3.5 shrink-0" />
          <span>
            {v.regulation_act} — <span className="text-slate-300">{v.gazette_clause}</span>
          </span>
        </div>

        <div className="mt-2.5 grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2 font-mono text-[11px]">
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Measured</div>
            <div className="mt-0.5 font-medium text-rose-300">{v.measured_value}</div>
          </div>
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500">Gazette Req.</div>
            <div className="mt-0.5 font-medium text-emerald-300">{v.required_value}</div>
          </div>
        </div>

        {v.dark_store_impact.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {v.dark_store_impact.map((imp, idx) => (
              <span
                key={idx}
                className="rounded border border-rose-500/25 bg-rose-500/10 px-1.5 py-0.5 text-[10px] font-medium text-rose-200"
              >
                {imp}
              </span>
            ))}
          </div>
        )}

        <div className="mt-2.5 flex items-start justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-950/50 p-2.5 text-xs text-slate-300">
          <div className="flex items-start gap-1.5">
            <Wrench className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span>{v.remediation}</span>
          </div>
          {v.box && onLocateOnRedline && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onLocateOnRedline(v.id);
              }}
              className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] font-medium text-sky-300 transition hover:border-sky-500/50 hover:bg-slate-800"
            >
              <Crosshair className="h-3 w-3" />
              Show on Redline
            </button>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-950/90">
      {/* Tabs */}
      <div className="grid grid-cols-4 border-b border-slate-800 bg-slate-900/90 p-1 text-xs">
        <button
          type="button"
          onClick={() => setTab('violations')}
          className={`flex items-center justify-center gap-1 rounded-lg py-2 font-medium transition ${
            tab === 'violations'
              ? 'bg-rose-500/20 text-rose-200'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <ShieldAlert className="h-3.5 w-3.5" />
          Issues ({report.violations.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('metrology')}
          className={`flex items-center justify-center gap-1 rounded-lg py-2 font-medium transition ${
            tab === 'metrology'
              ? 'bg-sky-500/20 text-sky-200'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          mm Ratios ({report.measurements.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('declarations')}
          className={`flex items-center justify-center gap-1 rounded-lg py-2 font-medium transition ${
            tab === 'declarations'
              ? 'bg-indigo-500/20 text-indigo-200'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <FileText className="h-3.5 w-3.5" />
          Fields
        </button>
        <button
          type="button"
          onClick={() => setTab('passed')}
          className={`flex items-center justify-center gap-1 rounded-lg py-2 font-medium transition ${
            tab === 'passed'
              ? 'bg-emerald-500/20 text-emerald-200'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          Passed ({report.passed_checks.length})
        </button>
      </div>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto p-4">
        {tab === 'violations' && (
          <>
            {report.violations.length === 0 ? (
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-6 text-center">
                <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" />
                <h4 className="mt-2 text-sm font-semibold text-emerald-200">
                  Zero Statutory Violations Detected
                </h4>
                <p className="mt-1 text-xs text-slate-400">
                  All checked FSSAI, Legal Metrology, and Dark-Store criteria passed for this die-line.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
                {report.violations.map(renderViolationCard)}
              </div>
            )}
          </>
        )}

        {tab === 'metrology' && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {report.measurements.map((m, idx) => (
              <div
                key={idx}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-100">{m.label}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                      m.is_compliant
                        ? 'bg-emerald-500/15 text-emerald-300'
                        : 'bg-rose-500/15 text-rose-300'
                    }`}
                  >
                    {m.measurement_source.toUpperCase()}
                  </span>
                </div>
                {m.extracted_text && (
                  <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                    "{m.extracted_text}"
                  </div>
                )}
                <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[11px]">
                  <div className="rounded bg-slate-950/80 p-1.5">
                    <span className="text-slate-500">Height: </span>
                    <span className="text-slate-100">
                      {m.measured_height_mm !== null ? `${m.measured_height_mm.toFixed(2)} mm` : '—'}
                    </span>
                    {m.required_min_height_mm !== null && (
                      <span className="text-slate-500"> / ≥{m.required_min_height_mm.toFixed(1)}mm</span>
                    )}
                  </div>
                  <div className="rounded bg-slate-950/80 p-1.5">
                    <span className="text-slate-500">W/H Ratio: </span>
                    <span className="text-slate-100">
                      {m.width_to_height_ratio !== null ? m.width_to_height_ratio.toFixed(2) : '—'}
                    </span>
                  </div>
                  {m.distance_to_brand_mm !== null && (
                    <div className="rounded bg-slate-950/80 p-1.5">
                      <span className="text-slate-500">Brand Gap: </span>
                      <span className="text-slate-100">{m.distance_to_brand_mm.toFixed(1)} mm</span>
                    </div>
                  )}
                  {m.contrast_ratio !== null && (
                    <div className="rounded bg-slate-950/80 p-1.5">
                      <span className="text-slate-500">Contrast: </span>
                      <span className="text-slate-100">{m.contrast_ratio.toFixed(1)}:1</span>
                    </div>
                  )}
                </div>
                {m.clear_zone && (
                  <div className="mt-2 rounded border border-slate-800 bg-slate-950/60 p-1.5 font-mono text-[10px] text-slate-300">
                    Rule-8 Clear Zone — T:{m.clear_zone.top_mm} B:{m.clear_zone.bottom_mm} L:
                    {m.clear_zone.left_mm} R:{m.clear_zone.right_mm} mm (Req ≥
                    {m.clear_zone.required_vertical_mm}v / {m.clear_zone.required_horizontal_mm}h)
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === 'declarations' && (
          <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3 font-mono text-xs">
            {[
              ['Brand', report.extracted_declarations.brand_name],
              ['Product', report.extracted_declarations.product_name],
              ['MRP Text', report.extracted_declarations.mrp_text],
              ['Incl. All Taxes', report.extracted_declarations.mrp_has_incl_taxes ? 'Yes' : 'MISSING'],
              ['Net Weight', report.extracted_declarations.net_weight_text],
              [
                report.category === 'food' ? 'FSSAI License' : 'CDSCO Mfg Lic',
                report.category === 'food'
                  ? report.extracted_declarations.fssai_license
                  : report.extracted_declarations.cosmetic_mfg_license,
              ],
              ['Dietary Mark', report.extracted_declarations.veg_non_veg_type],
              ['Batch No.', report.extracted_declarations.batch_no],
              ['Mfg / Exp', `${report.extracted_declarations.mfg_date ?? '—'} / ${report.extracted_declarations.exp_date ?? '—'}`],
              ['Origin', report.extracted_declarations.country_of_origin],
              ['Customer Care', report.extracted_declarations.customer_care_text],
              ['Barcode', report.extracted_declarations.barcode_value || (report.extracted_declarations.barcode_detected ? 'Detected' : 'Missing')],
              ['Ingredients', report.extracted_declarations.ingredients_present ? 'Present' : 'MISSING'],
              ['Nutrition Panel', report.extracted_declarations.nutrition_table_present ? 'Present' : 'MISSING / N/A'],
              ['Allergen Advice', report.extracted_declarations.allergen_declaration_present ? 'Present' : 'MISSING / N/A'],
            ].map(([k, val], idx) => (
              <div key={idx} className="flex items-start justify-between gap-3 border-b border-slate-800/60 pb-1.5">
                <span className="text-slate-500">{k}</span>
                <span
                  className={`max-w-[65%] text-right ${
                    val === 'MISSING' || !val ? 'text-rose-400' : 'text-slate-200'
                  }`}
                >
                  {val || '—'}
                </span>
              </div>
            ))}
          </div>
        )}

        {tab === 'passed' && (
          <>
            {report.passed_checks.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 text-center text-xs text-slate-400">
                <AlertOctagon className="mx-auto mb-2 h-6 w-6 text-slate-500" />
                No passed telemetry items recorded yet.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {report.passed_checks.map(renderViolationCard)}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
