import React, { useRef, useState } from 'react';
import {
  ArrowRight,
  FileUp,
  IndianRupee,
  Layers,
  Package,
  Sparkles,
  UploadCloud,
} from 'lucide-react';
import type { AuditCategory, PackageGeometry, SampleMetadata } from '../types';

export const PRESET_SIZES = [
  { id: 'auto', label: 'Auto-detect (from PDF/AI TrimBox or PNG DPI)', w: '', h: '' },
  { id: 'pouch_bar', label: 'Protein Bar Pouch (170 × 115 mm)', w: '170', h: '115' },
  { id: 'serum_box', label: 'Cosmetic Serum Carton (150 × 125 mm)', w: '150', h: '125' },
  { id: 'oats_pouch', label: 'Stand-up Food Pouch (210 × 150 mm)', w: '210', h: '150' },
  { id: 'jar_wrap', label: 'Cylindrical Jar Wrap (220 × 85 mm)', w: '220', h: '85' },
];

interface UploadFrameProps {
  category: AuditCategory;
  onCategoryChange: (cat: AuditCategory) => void;
  geometry: PackageGeometry;
  onGeometryChange: (geom: PackageGeometry) => void;
  presetId: string;
  onPresetChange: (id: string) => void;
  dieWidthMm: string;
  onDieWidthChange: (val: string) => void;
  dieHeightMm: string;
  onDieHeightChange: (val: string) => void;
  printRunValue: string;
  onPrintRunValueChange: (val: string) => void;
  samples: SampleMetadata[];
  activeSampleFilename?: string;
  uploadedFile: File | null;
  loading: boolean;
  onFileSelect: (file: File) => void;
  onRunSample: (sampleId: string) => void;
  hasReport: boolean;
  onGoToSummary: () => void;
}

export const UploadFrame: React.FC<UploadFrameProps> = ({
  category,
  onCategoryChange,
  geometry,
  onGeometryChange,
  presetId,
  onPresetChange,
  dieWidthMm,
  onDieWidthChange,
  dieHeightMm,
  onDieHeightChange,
  printRunValue,
  onPrintRunValueChange,
  samples,
  activeSampleFilename,
  uploadedFile,
  loading,
  onFileSelect,
  onRunSample,
  hasReport,
  onGoToSummary,
}) => {
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6 py-2">
      {/* Friendly Hero Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">
            Check your packaging before it goes to print
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Upload your label artwork to verify FSSAI, Legal Metrology font ratios, and Blinkit/Zepto compliance in seconds.
          </p>
        </div>
        {hasReport && (
          <button
            type="button"
            onClick={onGoToSummary}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:bg-slate-800"
          >
            Return to Current Audit
            <ArrowRight className="h-3.5 w-3.5 text-sky-400" />
          </button>
        )}
      </div>

      {/* Main 2-Column Calm Setup Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Artwork Uploader */}
        <div className="space-y-5 lg:col-span-7">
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
              if (f) onFileSelect(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`group flex min-h-[250px] cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition ${
              dragActive
                ? 'border-rose-400 bg-rose-500/10'
                : 'border-slate-700/90 bg-slate-900/50 hover:border-slate-500 hover:bg-slate-900/80'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.ai,.svg,.png,.jpg,.jpeg,.webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) onFileSelect(f);
              }}
            />
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-500/15 text-rose-400 ring-1 ring-rose-500/30 transition group-hover:scale-105">
              <UploadCloud className="h-7 w-7" />
            </div>
            <h3 className="mt-4 text-base font-semibold text-white">
              Drop your packaging die-line here
            </h3>
            <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
              Supports Adobe Illustrator <code className="text-slate-200">.ai</code> (PDF-compatible),
              vector <code className="text-slate-200">.pdf</code>, <code className="text-slate-200">.svg</code>,
              or high-res <code className="text-slate-200">.png / .jpg</code> artwork.
            </p>
            <div className="mt-5 inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white shadow-lg shadow-rose-950/50 transition group-hover:bg-rose-500">
              <FileUp className="h-4 w-4" />
              Choose File from Computer
            </div>
            {uploadedFile && (
              <p className="mt-3 text-xs text-sky-300">
                Last uploaded: <span className="font-medium">{uploadedFile.name}</span>
              </p>
            )}
          </div>

          {/* Try Sample Packaging Packs */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-slate-100">
                  Or try a sample D2C label
                </h3>
              </div>
              <span className="text-xs text-slate-500">1-click demo</span>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              {samples.map((s) => {
                const isActive = activeSampleFilename === s.filename;
                return (
                  <button
                    key={s.id}
                    type="button"
                    disabled={loading}
                    onClick={() => onRunSample(s.id)}
                    className={`flex flex-col justify-between rounded-xl border p-3 text-left transition ${
                      isActive
                        ? 'border-rose-500/60 bg-rose-500/10'
                        : 'border-slate-800 bg-slate-950/60 hover:border-slate-600 hover:bg-slate-900'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-1.5">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            s.category === 'food'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-pink-500/15 text-pink-300'
                          }`}
                        >
                          {s.category}
                        </span>
                        <span className="font-mono text-[10px] text-slate-500">
                          {s.die_width_mm}×{s.die_height_mm}
                        </span>
                      </div>
                      <div className="mt-2 text-xs font-semibold text-slate-100 leading-snug">
                        {s.title.split('(')[0].trim()}
                      </div>
                    </div>
                    <div className="mt-2 text-[11px] text-slate-400 line-clamp-2">
                      {s.title.includes('Compliant')
                        ? 'Passes all FSSAI & dark-store rules'
                        : 'Contains real compliance flaws'}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right: Simple Package Settings */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 lg:col-span-5 flex flex-col justify-between space-y-5">
          <div className="space-y-4">
            <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
              <Package className="h-4 w-4 text-sky-400" />
              <h3 className="text-sm font-semibold text-slate-100">Package &amp; Print Settings</h3>
            </div>

            {/* Category */}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Product Category
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => onCategoryChange('food')}
                  className={`rounded-xl border py-2.5 text-xs font-semibold transition ${
                    category === 'food'
                      ? 'border-emerald-500/50 bg-emerald-500/15 text-emerald-200'
                      : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Food &amp; Beverage
                </button>
                <button
                  type="button"
                  onClick={() => onCategoryChange('cosmetic')}
                  className={`rounded-xl border py-2.5 text-xs font-semibold transition ${
                    category === 'cosmetic'
                      ? 'border-pink-500/50 bg-pink-500/15 text-pink-200'
                      : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  Cosmetics &amp; Personal Care
                </button>
              </div>
            </div>

            {/* Size Preset */}
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Label Dimensions (for PNG/JPG files)
              </label>
              <select
                value={presetId}
                onChange={(e) => onPresetChange(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
              >
                {PRESET_SIZES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>

            {/* Width / Height mm */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Width (mm)</label>
                <input
                  type="number"
                  placeholder="Auto from PDF"
                  value={dieWidthMm}
                  onChange={(e) => onDieWidthChange(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Height (mm)</label>
                <input
                  type="number"
                  placeholder="Auto from PDF"
                  value={dieHeightMm}
                  onChange={(e) => onDieHeightChange(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
                />
              </div>
            </div>

            {/* Geometry & Print Run Value */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Pack Shape</label>
                <select
                  value={geometry}
                  onChange={(e) => onGeometryChange(e.target.value as PackageGeometry)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
                >
                  <option value="rectangular">Pouch / Box</option>
                  <option value="cylindrical">Bottle / Jar (40%)</option>
                  <option value="other">Other Shape (40%)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Print Run Value</label>
                <div className="relative">
                  <IndianRupee className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                  <input
                    type="number"
                    value={printRunValue}
                    onChange={(e) => onPrintRunValueChange(e.target.value)}
                    className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2 pl-7 pr-2 font-mono text-xs text-slate-100"
                  />
                </div>
              </div>
            </div>
          </div>

          {uploadedFile ? (
            <button
              type="button"
              disabled={loading}
              onClick={() => onFileSelect(uploadedFile)}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 py-2.5 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:opacity-50"
            >
              <Layers className="h-4 w-4" />
              Re-Audit {uploadedFile.name} with These Settings
            </button>
          ) : (
            <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3 text-[11px] leading-relaxed text-slate-400">
              Tip: Vector <strong className="text-slate-200">.pdf</strong> and Adobe{' '}
              <strong className="text-slate-200">.ai</strong> files automatically read exact millimeter
              dimensions from the file&apos;s TrimBox.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
