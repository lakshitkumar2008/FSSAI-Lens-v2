import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileCheck2,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Store,
  Wrench,
} from 'lucide-react';
import type { AuditReport } from '../types';

interface SummaryFrameProps {
  report: AuditReport;
  exportingPdf: boolean;
  onExportPdf: () => void;
  onOpenRedline: () => void;
  onOpenFixes: () => void;
}

export const SummaryFrame: React.FC<SummaryFrameProps> = ({
  report,
  exportingPdf,
  onExportPdf,
  onOpenRedline,
  onOpenFixes,
}) => {
  const isBlocked = report.print_readiness_verdict.includes('BLOCKED');
  const isConditional = report.print_readiness_verdict.includes('CONDITIONAL');

  const critCount = report.violations.filter((v) => v.severity === 'critical').length;
  const highCount = report.violations.filter((v) => v.severity === 'high').length;
  const warnCount = report.violations.filter((v) => v.severity === 'warning').length;

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 py-2">
      {/* Executive Readiness Hero */}
      <div
        className={`rounded-2xl border p-6 shadow-xl ${
          isBlocked
            ? 'border-rose-500/40 bg-gradient-to-br from-rose-950/50 via-slate-900 to-slate-950'
            : isConditional
            ? 'border-amber-500/40 bg-gradient-to-br from-amber-950/40 via-slate-900 to-slate-950'
            : 'border-emerald-500/40 bg-gradient-to-br from-emerald-950/40 via-slate-900 to-slate-950'
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-full border border-slate-700 bg-slate-900/90 px-2.5 py-0.5 font-mono text-slate-300">
                {report.filename}
              </span>
              <span className="rounded-full border border-slate-700 bg-slate-900/90 px-2.5 py-0.5 font-mono text-sky-300">
                {report.dimensions.pdp_area_cm2} cm² PDP · {report.dimensions.pdp_tier_label}
              </span>
            </div>

            <div className="flex items-center gap-3 pt-1">
              {isBlocked ? (
                <ShieldAlert className="h-8 w-8 shrink-0 text-rose-400" />
              ) : isConditional ? (
                <AlertTriangle className="h-8 w-8 shrink-0 text-amber-400" />
              ) : (
                <ShieldCheck className="h-8 w-8 shrink-0 text-emerald-400" />
              )}
              <h2 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
                {report.print_readiness_verdict}
              </h2>
            </div>

            <p className="text-sm leading-relaxed text-slate-300">{report.summary_executive}</p>

            <div className="flex flex-wrap items-center gap-3 pt-2 text-xs">
              <span className="rounded-lg bg-slate-950/70 px-3 py-1.5 text-slate-300">
                Financial Exposure:{' '}
                <strong className={isBlocked ? 'text-rose-300' : 'text-emerald-300'}>
                  {report.estimated_fine_exposure_inr}
                </strong>
              </span>
              <span className="rounded-lg bg-slate-950/70 px-3 py-1.5 font-mono text-slate-300">
                {critCount} Critical · {highCount} High · {warnCount} Warnings ·{' '}
                {report.passed_checks.length} Passed
              </span>
            </div>
          </div>

          {/* Score Badge */}
          <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-950/80 px-6 py-4 text-center">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Compliance Score
            </span>
            <div
              className={`mt-1 font-mono text-4xl font-bold ${
                report.compliance_score >= 85
                  ? 'text-emerald-400'
                  : report.compliance_score >= 55
                  ? 'text-amber-400'
                  : 'text-rose-400'
              }`}
            >
              {report.compliance_score}
              <span className="text-base text-slate-500">/100</span>
            </div>
            <span className="mt-1 font-mono text-[10px] text-slate-500">
              {report.gemini_mode === 'gemini_multimodal' ? 'Gemini Vision + CV' : 'Vector + CV Engine'}
            </span>
          </div>
        </div>

        {/* Primary Frame Navigation Actions */}
        <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-slate-800/80 pt-5">
          <button
            type="button"
            onClick={onOpenRedline}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white shadow-lg shadow-rose-950/40 transition hover:bg-rose-500"
          >
            <ScanLine className="h-4 w-4" />
            Inspect Visual Redline
            <ArrowRight className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={onOpenFixes}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 py-2.5 text-xs font-semibold text-slate-100 transition hover:border-slate-500 hover:bg-slate-800"
          >
            <Wrench className="h-4 w-4 text-amber-400" />
            Review {report.violations.length} Fixes &amp; mm Ratios
            <ArrowRight className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={onExportPdf}
            disabled={exportingPdf}
            className="ml-auto inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-950 px-4 py-2.5 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:bg-slate-900 disabled:opacity-50"
          >
            <FileCheck2 className="h-4 w-4 text-sky-400" />
            {exportingPdf ? 'Generating PDF...' : 'Download Audit Certificate (PDF)'}
          </button>
        </div>
      </div>

      {/* Dark-Store Channel Readiness Cards */}
      <div>
        <div className="mb-3 flex items-center gap-2">
          <Store className="h-4 w-4 text-amber-400" />
          <h3 className="text-sm font-semibold text-slate-200">
            Dark-Store &amp; Marketplace Readiness
          </h3>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {report.dark_store_gates.map((g) => (
            <div
              key={g.platform}
              className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold text-white">{g.platform}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-bold ${
                      g.status === 'DELIST_RISK'
                        ? 'bg-rose-500/20 text-rose-300'
                        : g.status === 'HOLD_GRN'
                        ? 'bg-amber-500/20 text-amber-300'
                        : 'bg-emerald-500/20 text-emerald-300'
                    }`}
                  >
                    {g.status === 'DELIST_RISK'
                      ? 'DELIST RISK'
                      : g.status === 'HOLD_GRN'
                      ? 'GRN HOLD'
                      : 'APPROVED'}
                  </span>
                </div>

                {g.blockers.length > 0 ? (
                  <ul className="mt-3 space-y-1.5 text-xs text-slate-300">
                    {g.blockers.slice(0, 3).map((b, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-400" />
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="mt-3 flex items-center gap-2 text-xs text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>All warehouse intake &amp; listing checks passed.</span>
                  </div>
                )}
              </div>

              <div className="mt-4 border-t border-slate-800/70 pt-2.5 font-mono text-[11px] text-slate-400">
                Channel Score: <strong className="text-slate-200">{g.score}/100</strong>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
