import { useCallback, useEffect, useState } from 'react';
import {
  ClipboardCheck,
  KeyRound,
  LayoutDashboard,
  Loader2,
  ScanLine,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react';
import { RedlineCanvas } from './components/RedlineCanvas';
import { SummaryFrame } from './components/SummaryFrame';
import { PRESET_SIZES, UploadFrame } from './components/UploadFrame';
import { ViolationPanel } from './components/ViolationPanel';
import type {
  AuditCategory,
  AuditReport,
  PackageGeometry,
  SampleMetadata,
} from './types';

type ActiveFrame = 'upload' | 'summary' | 'redline' | 'fixes';

export function App() {
  const [activeFrame, setActiveFrame] = useState<ActiveFrame>('summary');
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
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);

  // Gemini Multimodal API Key state (stored only in sessionStorage)
  const [geminiKey, setGeminiKey] = useState<string>(
    () => sessionStorage.getItem('fssai_lens_gemini_key') || ''
  );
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
        setActiveFrame('summary');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to audit sample');
      } finally {
        setLoading(false);
      }
    },
    [geminiKey, geminiModel, printRunValue, samples]
  );

  // Auto-load the showcase sample on first paint so all frames are immediately populated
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
        if (!overrideWidthMm) {
          setActiveFrame('summary');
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

  const navFrames: Array<{
    id: ActiveFrame;
    label: string;
    icon: typeof UploadCloud;
    badge?: string | number;
    disabled?: boolean;
  }> = [
    { id: 'upload', label: '1. Upload & Setup', icon: UploadCloud },
    { id: 'summary', label: '2. Audit Summary', icon: LayoutDashboard, disabled: !report },
    { id: 'redline', label: '3. Visual Redline', icon: ScanLine, disabled: !report },
    {
      id: 'fixes',
      label: '4. Fixes & Ratios',
      icon: ClipboardCheck,
      badge: report ? report.violations.length : undefined,
      disabled: !report,
    },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      {/* Clean Top Bar with Distinct Frame Navigation Buttons */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          {/* Brand Identity */}
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-rose-500 to-amber-500 text-white shadow-lg shadow-rose-500/20">
              <ScanLine className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-white">FSSAI-Lens</h1>
              <p className="text-[11px] text-slate-400">Packaging Compliance Studio</p>
            </div>
          </div>

          {/* 4 Distinct Frame Navigation Buttons */}
          <nav
            aria-label="Workspace frames"
            className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/90 p-1"
          >
            {navFrames.map((item) => {
              const Icon = item.icon;
              const isActive = activeFrame === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  disabled={item.disabled}
                  onClick={() => setActiveFrame(item.id)}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    isActive
                      ? 'bg-rose-600 text-white shadow-md shadow-rose-950/50'
                      : item.disabled
                      ? 'cursor-not-allowed text-slate-600'
                      : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                  {item.badge !== undefined && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] leading-none ${
                        isActive
                          ? 'bg-white/20 text-white'
                          : 'bg-rose-500/20 text-rose-300'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Gemini Key Action */}
          <button
            type="button"
            onClick={() => {
              setKeyDraft(geminiKey);
              setShowKeyModal(true);
            }}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
              geminiReady
                ? 'border-sky-500/40 bg-sky-500/15 text-sky-200 hover:bg-sky-500/25'
                : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500 hover:text-white'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5 text-sky-400" />
            {geminiReady ? 'Gemini Active' : 'Add Gemini Key'}
          </button>
        </div>
      </header>

      {/* Main Single-Focus Frame Container */}
      <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col px-4 py-6">
        {error && (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-rose-500/40 bg-rose-950/40 px-4 py-3 text-xs text-rose-200">
            <span>{error}</span>
            <button type="button" onClick={() => setError(null)}>
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {loading ? (
          <div className="flex flex-1 flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/40 p-16 text-center">
            <Loader2 className="h-10 w-10 animate-spin text-rose-400" />
            <h3 className="mt-4 text-base font-semibold text-white">
              Inspecting your packaging label...
            </h3>
            <p className="mt-1.5 max-w-md text-xs text-slate-400">
              Measuring millimeter font ratios, checking Rule 8 clear zones, and validating FSSAI &amp; Legal Metrology rules.
            </p>
          </div>
        ) : (
          <>
            {activeFrame === 'upload' && (
              <UploadFrame
                category={category}
                onCategoryChange={setCategory}
                geometry={geometry}
                onGeometryChange={setGeometry}
                presetId={presetId}
                onPresetChange={handlePresetChange}
                dieWidthMm={dieWidthMm}
                onDieWidthChange={(v) => {
                  setPresetId('custom');
                  setDieWidthMm(v);
                }}
                dieHeightMm={dieHeightMm}
                onDieHeightChange={(v) => {
                  setPresetId('custom');
                  setDieHeightMm(v);
                }}
                printRunValue={printRunValue}
                onPrintRunValueChange={setPrintRunValue}
                samples={samples}
                activeSampleFilename={report?.filename}
                uploadedFile={uploadedFile}
                loading={loading}
                onFileSelect={(f) => void runFileAudit(f)}
                onRunSample={(id) => void runSampleAudit(id)}
                hasReport={Boolean(report)}
                onGoToSummary={() => setActiveFrame('summary')}
              />
            )}

            {activeFrame === 'summary' && report && (
              <SummaryFrame
                report={report}
                exportingPdf={exportingPdf}
                onExportPdf={() => void handleExportPdf()}
                onOpenRedline={() => setActiveFrame('redline')}
                onOpenFixes={() => setActiveFrame('fixes')}
              />
            )}

            {activeFrame === 'redline' && report && (
              <div className="h-[calc(100vh-140px)] min-h-[620px]">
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
                  onOpenViolationDetails={(id) => {
                    setSelectedViolationId(id);
                    setActiveFrame('fixes');
                  }}
                />
              </div>
            )}

            {activeFrame === 'fixes' && report && (
              <div className="h-[calc(100vh-140px)] min-h-[620px]">
                <ViolationPanel
                  report={report}
                  selectedViolationId={selectedViolationId}
                  onSelectViolation={setSelectedViolationId}
                  onLocateOnRedline={(id) => {
                    setSelectedViolationId(id);
                    setActiveFrame('redline');
                  }}
                />
              </div>
            )}
          </>
        )}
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
              Vector PDF &amp; Adobe <code className="text-slate-100">.ai</code> die-lines run deterministically offline.
              Adding a Gemini API key enables full Multimodal Vision OCR and visual claim auditing on flat PNG/JPG artwork.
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
