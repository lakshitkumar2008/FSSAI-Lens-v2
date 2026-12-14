import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileUp,
  IndianRupee,
  KeyRound,
  Layers,
  Loader2,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Store,
  UploadCloud,
  X,
} from 'lucide-react';
import { RedlineCanvas } from './components/RedlineCanvas';
import { ViolationPanel } from './components/ViolationPanel';
import type {
  AuditCategory,
  AuditReport,
  PackageGeometry,
  SampleMetadata,
} from './types';

const PRESET_SIZES = [
  { id: 'auto', label: 'Auto (PDF/AI TrimBox or PNG DPI)', w: '', h: '' },
  { id: 'pouch_bar', label: 'Protein Bar Pouch (170 × 115 mm)', w: '170', h: '115' },
  { id: 'serum_box', label: 'Cosmetic Serum Carton (150 × 125 mm)', w: '150', h: '125' },
  { id: 'oats_pouch', label: 'Stand-up Food Pouch (210 × 150 mm)', w: '210', h: '150' },
  { id: 'jar_wrap', label: 'Cylindrical Jar Wrap (220 × 85 mm)', w: '220', h: '85' },
];

export function App() {
  const [samples, setSamples] = useState<SampleMetadata[]>([]);
  const [report, setReport] = useState<AuditReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedViolationId, setSelectedViolationId] = useState<string | null>(null);

  // Audit configuration state
  const [category, setCategory] = useState<AuditCategory>('food');
  const [geometry, setGeometry] = useState<PackageGeometry>('rectangular');
  const [presetId, setPresetId] = useState<string>('auto');
  const [dieWidthMm, setDieWidthMm] = useState<string>('');
  const [dieHeightMm, setDieHeightMm] = useState<string>('');
  const [printRunValue, setPrintRunValue] = useState<string>('500000');

  // Last uploaded file kept in memory so 2-Point Ruler Calibrate can re-audit cleanly
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Gemini Multimodal API Key state (stored only in sessionStorage)
  const [geminiKey, setGeminiKey] = useState<string>(() => sessionStorage.getItem('fssai_lens_gemini_key') || '');
  const [geminiModel, setGeminiModel] = useState<string>('gemini-2.5-flash');
  const [envKeyConfigured, setEnvKeyConfigured] = useState(false);
  const [showKeyModal, setShowKeyModal] = useState(false);
  const [keyDraft, setKeyDraft] = useState('');

  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then((data) => {
        setEnvKeyConfigured(Boolean(data?.gemini_env_configured));
      })
      .catch(() => {});

    fetch('/api/samples')
      .then((r) => r.json())
      .then((list: SampleMetadata[]) => {
        setSamples(list);
      })
      .catch(() => {});
  }, []);

  const runSampleAudit = useCallback(
    async (sampleId: string) => {
      setLoading(true);
      setError(null);
      setSelectedViolationId(null);
      setUploadedFile(null);
      try {
        const sampleMeta = samples.find((s) => s.id === sampleId);
        if (sampleMeta) {
          setCategory(sampleMeta.category);
          setGeometry(sampleMeta.geometry);
        }
        const fd = new FormData();
        fd.append('print_run_value_inr', String(Number(printRunValue) || 500000));
        fd.append('preferred_model', geminiModel);

        const headers: Record<string, string> = {};
        if (geminiKey.trim()) {
          headers['X-Gemini-Api-Key'] = geminiKey.trim();
        }
        const res = await fetch(`/api/audit/sample/${sampleId}`, {
          method: 'POST',
          headers,
          body: fd,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(err.detail || 'Sample audit failed');
        }
        const data: AuditReport = await res.json();
        setReport(data);
        if (data.violations.length > 0) {
          setSelectedViolationId(data.violations[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to audit sample');
      } finally {
        setLoading(false);
      }
    },
    [geminiKey, geminiModel, printRunValue, samples]
  );

  // Auto-load the primary high-risk demo die-line on first paint so workspace is immediately actionable
  useEffect(() => {
    if (!report && samples.length > 0) {
      void runSampleAudit(samples[0].id);
    }
  }, [samples]); // eslint-disable-line react-hooks/exhaustive-deps

  const runFileAudit = useCallback(
    async (file: File, overrideWidthMm?: number, calHint?: string) => {
      setLoading(true);
      setError(null);
      setSelectedViolationId(null);
      setUploadedFile(file);
      try {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('category', category);
        fd.append('geometry', geometry);
        fd.append('print_run_value_inr', String(Number(printRunValue) || 500000));
        fd.append('preferred_model', geminiModel);

        const wVal = overrideWidthMm ? String(overrideWidthMm) : dieWidthMm.trim();
        if (wVal) fd.append('die_width_mm', wVal);
        if (!overrideWidthMm && dieHeightMm.trim()) fd.append('die_height_mm', dieHeightMm.trim());
        if (calHint) fd.append('calibration_source_hint', calHint);

        const headers: Record<string, string> = {};
        if (geminiKey.trim()) {
          headers['X-Gemini-Api-Key'] = geminiKey.trim();
        }

        const res = await fetch('/api/audit', {
          method: 'POST',
          headers,
          body: fd,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: res.statusText }));
          throw new Error(err.detail || 'Audit failed');
        }
        const data: AuditReport = await res.json();
        setReport(data);
        if (data.violations.length > 0) {
          setSelectedViolationId(data.violations[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to process die-line');
      } finally {
        setLoading(false);
      }
    },
    [category, dieHeightMm, dieWidthMm, geminiKey, geminiModel, geometry, printRunValue]
  );

  const handleExportPdf = async () => {
    if (!report) return;
    setExportingPdf(true);
    try {
      const res = await fetch('/api/export-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(report),
      });
      if (!res.ok) throw new Error('Failed to generate audit PDF');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `FSSAI-Lens-Audit-${report.audit_id}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PDF export error');
    } finally {
      setExportingPdf(false);
    }
  };

  const handlePresetChange = (id: string) => {
    setPresetId(id);
    const p = PRESET_SIZES.find((item) => item.id === id);
    if (p) {
      setDieWidthMm(p.w);
      setDieHeightMm(p.h);
      if (id === 'jar_wrap') setGeometry('cylindrical');
    }
  };

  const saveGeminiKey = () => {
    const trimmed = keyDraft.trim();
    setGeminiKey(trimmed);
    if (trimmed) {
      sessionStorage.setItem('fssai_lens_gemini_key', trimmed);
    } else {
      sessionStorage.removeItem('fssai_lens_gemini_key');
    }
    setShowKeyModal(false);
  };

  const geminiReady = Boolean(geminiKey.trim() || envKeyConfigured);

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      {/* Top Industrial Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-slate-950/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-rose-500 to-amber-500 text-white shadow-lg shadow-rose-500/20">
              <ScanLine className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">FSSAI-LENS</h1>
                <span className="rounded border border-rose-500/30 bg-rose-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-rose-300">
                  PRE-PRESS AUDITOR
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Legal Metrology (PC) Rules 2011 · FSSAI L&amp;D 2020 · Blinkit / Zepto / Amazon Dark-Store Gatekeeper
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Category Switcher */}
            <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setCategory('food')}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  category === 'food'
                    ? 'bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Food (FSSAI + LMPC)
              </button>
              <button
                type="button"
                onClick={() => setCategory('cosmetic')}
                className={`rounded-md px-3 py-1.5 font-medium transition ${
                  category === 'cosmetic'
                    ? 'bg-pink-500/20 text-pink-300 ring-1 ring-pink-500/40'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Cosmetics (CDSCO + LMPC)
              </button>
            </div>

            {/* Gemini Multimodal Key Pill */}
            <button
              type="button"
              onClick={() => {
                setKeyDraft(geminiKey);
                setShowKeyModal(true);
              }}
              className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                geminiReady
                  ? 'border-sky-500/40 bg-sky-500/15 text-sky-200 hover:bg-sky-500/25'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              {geminiReady ? `Gemini Multimodal (${geminiModel})` : 'Connect Gemini API Key'}
            </button>
          </div>
        </div>
      </header>

      {/* Main 3-Column Studio Workspace */}
      <main className="mx-auto grid w-full max-w-[1680px] flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-12">
        {/* LEFT RAIL: Die-Line Upload, Calibration & Sample Selector */}
        <aside className="space-y-4 lg:col-span-3">
          {/* Upload Dropzone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const f = e.dataTransfer.files?.[0];
              if (f) void runFileAudit(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-4 text-center transition ${
              dragActive
                ? 'border-rose-400 bg-rose-500/10'
                : 'border-slate-700 bg-slate-900/60 hover:border-slate-500 hover:bg-slate-900'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.ai,.svg,.png,.jpg,.jpeg,.webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void runFileAudit(f);
              }}
            />
            <UploadCloud className="mx-auto h-8 w-8 text-rose-400" />
            <div className="mt-2 text-sm font-semibold text-slate-100">
              Upload Raw Packaging Die-Line
            </div>
            <p className="mt-1 text-[11px] text-slate-400">
              Adobe <code className="text-slate-300">.ai</code> (PDF-compat), Vector{' '}
              <code className="text-slate-300">.pdf</code>, <code className="text-slate-300">.svg</code>, or{' '}
              <code className="text-slate-300">.png/.jpg</code>
            </p>
            <div className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200">
              <FileUp className="h-3.5 w-3.5 text-sky-400" />
              Select Artwork File
            </div>
          </div>

          {/* Physical Die-Line Calibration & Print Run Exposure */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Die-Line Calibration
              </span>
              <span className="font-mono text-[10px] text-sky-400">mm / cm² PDP</span>
            </div>

            <div className="space-y-2 text-xs">
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">SKU Die-Line Size Preset</label>
                <select
                  value={presetId}
                  onChange={(e) => handlePresetChange(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
                >
                  {PRESET_SIZES.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Width (mm)</label>
                  <input
                    type="number"
                    placeholder="Auto"
                    value={dieWidthMm}
                    onChange={(e) => {
                      setPresetId('custom');
                      setDieWidthMm(e.target.value);
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Height (mm)</label>
                  <input
                    type="number"
                    placeholder="Auto"
                    value={dieHeightMm}
                    onChange={(e) => {
                      setPresetId('custom');
                      setDieHeightMm(e.target.value);
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Pack Geometry</label>
                  <select
                    value={geometry}
                    onChange={(e) => setGeometry(e.target.value as PackageGeometry)}
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-200"
                  >
                    <option value="rectangular">Rectangular</option>
                    <option value="cylindrical">Cylindrical (40%)</option>
                    <option value="other">Other Shape (40%)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Print Run (₹)</label>
                  <div className="relative">
                    <IndianRupee className="absolute left-2 top-2 h-3 w-3 text-slate-500" />
                    <input
                      type="number"
                      value={printRunValue}
                      onChange={(e) => setPrintRunValue(e.target.value)}
                      className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-6 pr-2 font-mono text-xs text-slate-100"
                    />
                  </div>
                </div>
              </div>

              {uploadedFile && (
                <button
                  type="button"
                  onClick={() => void runFileAudit(uploadedFile)}
                  disabled={loading}
                  className="w-full rounded-lg bg-sky-600 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:opacity-50"
                >
                  Re-Run Audit on {uploadedFile.name}
                </button>
              )}
            </div>
          </div>

          {/* 1-Click Sample Die-Lines */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5">
            <div className="mb-2.5 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Sample Factory Die-Lines
              </span>
              <Layers className="h-3.5 w-3.5 text-slate-500" />
            </div>
            <div className="space-y-2">
              {samples.map((s) => {
                const isActive = report?.filename === s.filename;
                return (
                  <button
                    key={s.id}
                    type="button"
                    disabled={loading}
                    onClick={() => void runSampleAudit(s.id)}
                    className={`w-full rounded-lg border p-2.5 text-left transition ${
                      isActive
                        ? 'border-rose-500/50 bg-rose-500/10'
                        : 'border-slate-800 bg-slate-950/70 hover:border-slate-700 hover:bg-slate-900'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-100">{s.title}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono text-[9px] uppercase ${
                          s.category === 'food'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-pink-500/15 text-pink-300'
                        }`}
                      >
                        {s.category}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] leading-snug text-slate-400">{s.subtitle}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Dark-Store Gatekeeper Cards */}
          {report && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5">
              <div className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Store className="h-3.5 w-3.5 text-amber-400" />
                Dark-Store Intake Gates
              </div>
              <div className="space-y-2">
                {report.dark_store_gates.map((g) => (
                  <div
                    key={g.platform}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-100">{g.platform}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold ${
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
                    {g.blockers.length > 0 && (
                      <ul className="mt-1.5 space-y-0.5 text-[11px] text-slate-400">
                        {g.blockers.slice(0, 2).map((b, i) => (
                          <li key={i} className="truncate">
                            • {b}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </aside>

        {/* CENTER STAGE: Verdict Banner + Interactive CAD Redline Canvas */}
        <section className="flex flex-col gap-3 lg:col-span-5 xl:col-span-5">
          {error && (
            <div className="flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
              <span>{error}</span>
              <button type="button" onClick={() => setError(null)}>
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {loading ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-slate-800 bg-slate-900/50 p-12 text-center">
              <Loader2 className="h-10 w-10 animate-spin text-rose-400" />
              <h3 className="mt-3 text-sm font-semibold text-slate-100">
                Measuring Pixel-to-Millimeter Metrology &amp; Gazette Rules...
              </h3>
              <p className="mt-1 text-xs text-slate-400">
                Running PyMuPDF TrimBox extraction, OpenCV clear-zone calipers &amp; claim inspection
              </p>
            </div>
          ) : report ? (
            <>
              {/* Executive Verdict Card */}
              <div
                className={`rounded-xl border p-3.5 ${
                  report.print_readiness_verdict.includes('BLOCKED')
                    ? 'border-rose-500/40 bg-gradient-to-r from-rose-950/60 via-slate-900 to-slate-900'
                    : report.print_readiness_verdict.includes('CONDITIONAL')
                    ? 'border-amber-500/40 bg-gradient-to-r from-amber-950/50 via-slate-900 to-slate-900'
                    : 'border-emerald-500/40 bg-gradient-to-r from-emerald-950/50 via-slate-900 to-slate-900'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    {report.print_readiness_verdict.includes('BLOCKED') ? (
                      <ShieldAlert className="h-7 w-7 text-rose-400" />
                    ) : report.print_readiness_verdict.includes('CONDITIONAL') ? (
                      <AlertTriangle className="h-7 w-7 text-amber-400" />
                    ) : (
                      <ShieldCheck className="h-7 w-7 text-emerald-400" />
                    )}
                    <div>
                      <div className="text-sm font-bold tracking-tight text-white">
                        {report.print_readiness_verdict}
                      </div>
                      <div className="text-[11px] text-slate-300">
                        Exposure: <strong className="text-rose-300">{report.estimated_fine_exposure_inr}</strong>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    <div className="text-right">
                      <div className="font-mono text-[10px] uppercase text-slate-400">Score</div>
                      <div
                        className={`font-mono text-2xl font-bold leading-none ${
                          report.compliance_score >= 85
                            ? 'text-emerald-400'
                            : report.compliance_score >= 55
                            ? 'text-amber-400'
                            : 'text-rose-400'
                        }`}
                      >
                        {report.compliance_score}
                        <span className="text-xs text-slate-500">/100</span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-700 bg-slate-950/80 px-2.5 py-1.5 font-mono text-[10px] text-slate-300">
                      <div className="flex items-center gap-1">
                        <Cpu className="h-3 w-3 text-sky-400" />
                        {report.gemini_mode === 'gemini_multimodal' ? 'GEMINI VISION' : 'CV + VECTOR'}
                      </div>
                      <div className="mt-0.5 text-slate-500">ID: {report.audit_id}</div>
                    </div>
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-300">{report.summary_executive}</p>
              </div>

              <div className="min-h-[540px] flex-1">
                <RedlineCanvas
                  report={report}
                  selectedViolationId={selectedViolationId}
                  onSelectViolation={setSelectedViolationId}
                  onExportPdf={() => void handleExportPdf()}
                  exportingPdf={exportingPdf}
                  onCalibrateWidthMm={
                    uploadedFile
                      ? (newWidth) => {
                          setDieWidthMm(String(newWidth));
                          void runFileAudit(uploadedFile, newWidth, 'reference_ruler');
                        }
                      : undefined
                  }
                />
              </div>
            </>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-slate-800 bg-slate-900/40 p-8 text-center">
              <CheckCircle2 className="h-10 w-10 text-slate-600" />
              <p className="mt-2 text-sm text-slate-400">
                Upload a packaging die-line or choose a factory sample on the left to start the audit.
              </p>
            </div>
          )}
        </section>

        {/* RIGHT INSPECTOR: Gazette Violations, mm Ratios & Extracted Fields */}
        <section className="h-[calc(100vh-88px)] min-h-[600px] lg:col-span-4">
          {report ? (
            <ViolationPanel
              report={report}
              selectedViolationId={selectedViolationId}
              onSelectViolation={setSelectedViolationId}
            />
          ) : (
            <div className="flex h-full items-center justify-center rounded-xl border border-slate-800 bg-slate-950/80 text-xs text-slate-500">
              Audit findings will appear here
            </div>
          )}
        </section>
      </main>

      {/* Gemini API Key Configuration Modal */}
      {showKeyModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <KeyRound className="h-5 w-5 text-sky-400" />
                <h3 className="text-sm font-bold text-white">Gemini Multimodal Vision Setup</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowKeyModal(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Vector PDF &amp; Adobe <code className="text-slate-100">.ai</code> die-lines run deterministically offline via PyMuPDF + OpenCV.
              Adding a Gemini API key enables full Multimodal Vision OCR, curved-text metrology localization, and deceptive-imagery auditing on flat PNG/JPG artwork.
            </p>

            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Gemini API Key (stored only in browser sessionStorage)
                </label>
                <input
                  type="password"
                  placeholder="AIzaSy..."
                  value={keyDraft}
                  onChange={(e) => setKeyDraft(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white focus:border-sky-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Multimodal Model
                </label>
                <select
                  value={geminiModel}
                  onChange={(e) => setGeminiModel(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                >
                  <option value="gemini-2.5-flash">gemini-2.5-flash (Fast High-Precision Vision)</option>
                  <option value="gemini-2.5-pro">gemini-2.5-pro (Deep Regulatory Reasoning)</option>
                </select>
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowKeyModal(false)}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={saveGeminiKey}
                className="rounded-lg bg-sky-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
              >
                Save Key
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
