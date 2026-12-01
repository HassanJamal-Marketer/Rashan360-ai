import { useEffect, useMemo, useState } from 'react';
import { Plus, ShieldAlert } from 'lucide-react';
import { PageHeader } from '../components/shared/StatusComponents';
import {
  CurrencyInput,
  DateInput,
  FileUpload,
  FormField,
} from '../components/ui/FormControls';
import { useAppState } from '../context/AppStateContext';
import { DEMO_RECEIPT, DEMO_SHELF_EVIDENCE } from '../data/demoFixtures';
import {
  ArithmeticCheckCard,
  AuditSummary,
  ComplaintDraftPreview,
  EvidencePreview,
  OfficialPriceComparison,
  ReceiptItemTable,
  ShelfPriceComparison,
} from '../features/haqcheck/HaqCheckComponents';
import { HaqCheckWorkflow } from '../features/haqcheck/HaqCheckWorkflow';
import {
  PROVISIONAL_CITIES,
  type EvidenceFileMeta,
  type ManualReceiptDraft,
  type ManualReceiptRow,
} from '../types/domain';
import {
  calculateReceiptArithmetic,
  validateEvidenceFile,
} from '../utils/finance';

const HAQ_STEPS = [
  { id: 1, label: '1. Add Evidence' },
  { id: 2, label: '2. Review Items' },
  { id: 3, label: '3. Verify 3 Layers' },
  { id: 4, label: '4. Audit Report' },
] as const;

export function HaqCheckPage() {
  const { effectivePrefs, demoMode, t } = useAppState();
  const [step, setStep] = useState<number>(1);
  const [files, setFiles] = useState<EvidenceFileMeta[]>([]);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [confirmedDuplicates, setConfirmedDuplicates] = useState<
    Record<string, boolean>
  >({});

  const [draft, setDraft] = useState<ManualReceiptDraft>(() =>
    demoMode
      ? DEMO_RECEIPT
      : {
          storeName: '',
          cityId: effectivePrefs.cityId,
          receiptDate: new Date().toISOString().slice(0, 10),
          declaredGrandTotalPkr: 0,
          rows: [
            {
              id: 'row-1',
              productName: '',
              brand: '',
              quantity: 1,
              unit: 'kg',
              unitPricePkr: 0,
              lineTotalPkr: 0,
              discountPkr: 0,
              taxPkr: 0,
            },
          ],
        }
  );

  // Revoke object URLs on unmount so no memory leaks occur
  useEffect(() => {
    return () => {
      files.forEach((f) => {
        if (f.previewUrl) URL.revokeObjectURL(f.previewUrl);
      });
    };
  }, [files]);

  const activeDraft = demoMode ? DEMO_RECEIPT : draft;
  const audit = useMemo(
    () => calculateReceiptArithmetic(activeDraft),
    [activeDraft]
  );

  const handleFile = (kind: EvidenceFileMeta['kind'], file: File) => {
    const check = validateEvidenceFile(file);
    if (!check.valid) {
      setUploadError(check.error);
      return;
    }
    setUploadError(null);
    const previewUrl =
      file.type.startsWith('image/') && typeof URL.createObjectURL === 'function'
        ? URL.createObjectURL(file)
        : null;
    setFiles((prev) => [
      ...prev,
      {
        id: `ev-${Date.now()}-${prev.length}`,
        kind,
        fileName: file.name,
        fileType: file.type,
        sizeBytes: file.size,
        previewUrl,
      },
    ]);
  };

  const removeFile = (id: string) => {
    setFiles((prev) => {
      const target = prev.find((f) => f.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((f) => f.id !== id);
    });
  };

  const addRow = () => {
    setDraft((prev) => ({
      ...prev,
      rows: [
        ...prev.rows,
        {
          id: `row-${Date.now()}-${prev.rows.length}`,
          productName: '',
          brand: '',
          quantity: 1,
          unit: 'kg',
          unitPricePkr: 0,
          lineTotalPkr: 0,
          discountPkr: 0,
          taxPkr: 0,
        },
      ],
    }));
  };

  const updateRow = (id: string, patch: Partial<ManualReceiptRow>) => {
    setDraft((prev) => ({
      ...prev,
      rows: prev.rows.map((r) => (r.id === id ? { ...r, ...patch } : r)),
    }));
  };

  const removeRow = (id: string) => {
    setDraft((prev) => ({
      ...prev,
      rows: prev.rows.filter((r) => r.id !== id),
    }));
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.haqcheckTitle}
        subtitle={t.pages.haqcheckSubtitle}
      />

      {!demoMode && <HaqCheckWorkflow />}

      {demoMode && (
        <>
          <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-white p-3.5 text-xs text-[#64748B]">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#14532D]" aria-hidden="true" />
            <span>
              Demo Mode preview: Showing isolated synthetic receipt fixtures. Disable Demo Mode to use Gemini multimodal extraction and private HaqCheck 2.0 auditing.
            </span>
          </div>

      {/* Stepper */}
      <nav aria-label="HaqCheck audit steps" className="flex gap-1.5 overflow-x-auto pb-1">
        {HAQ_STEPS.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => setStep(s.id)}
            aria-current={step === s.id ? 'step' : undefined}
            className={`min-h-11 shrink-0 rounded-xl px-3.5 py-2 text-xs font-semibold ${
              step === s.id
                ? 'bg-[#14532D] text-white'
                : 'border border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
            }`}
          >
            {s.label}
          </button>
        ))}
      </nav>

      {/* Step 1: Add Evidence */}
      {step === 1 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Step 1: Add Receipt, Shelf Tag, or Promotion Evidence
          </h2>

          <div className="grid gap-3 sm:grid-cols-3">
            <FileUpload
              id="upload-receipt"
              label="Upload Receipt / PDF"
              description="JPG, PNG, WebP, or PDF (max 5 MB)"
              onFileSelected={(file) => handleFile('receipt', file)}
            />
            <FileUpload
              id="upload-shelf"
              label="Shelf-Price Photo"
              description="Capture or upload shelf tag"
              capture="environment"
              onFileSelected={(file) => handleFile('shelf', file)}
            />
            <FileUpload
              id="upload-promo"
              label="Promotional Offer"
              description="Flyer or promo sign evidence"
              onFileSelected={(file) => handleFile('promo', file)}
            />
          </div>

          {uploadError && (
            <p
              role="alert"
              data-testid="upload-error"
              className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-[#DC2626]"
            >
              {uploadError}
            </p>
          )}

          <EvidencePreview files={files} onRemove={removeFile} />
        </section>
      )}

      {/* Step 2: Manual Receipt Entry / Review */}
      {step === 2 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#0F172A]">
              Step 2: Review or Enter Receipt Items
            </h2>
            {!demoMode && (
              <button
                type="button"
                onClick={addRow}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#14532D] px-3.5 py-2 text-xs font-semibold text-white"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add receipt row
              </button>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <FormField id="rec-store" label="Store name">
              <input
                id="rec-store"
                type="text"
                value={activeDraft.storeName}
                disabled={demoMode}
                onChange={(e) =>
                  setDraft((prev) => ({ ...prev, storeName: e.target.value }))
                }
                placeholder="e.g. Neighborhood Mart"
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
              />
            </FormField>

            <FormField id="rec-city" label={t.common.city}>
              <select
                id="rec-city"
                value={activeDraft.cityId}
                disabled={demoMode}
                onChange={(e) =>
                  setDraft((prev) => ({ ...prev, cityId: e.target.value }))
                }
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
              >
                {PROVISIONAL_CITIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nameEn}
                  </option>
                ))}
              </select>
            </FormField>

            <FormField id="rec-date" label="Receipt date">
              <DateInput
                id="rec-date"
                value={activeDraft.receiptDate}
                onChange={(val) =>
                  setDraft((prev) => ({ ...prev, receiptDate: val }))
                }
              />
            </FormField>

            <FormField id="rec-grand-total" label="Printed Grand Total">
              <CurrencyInput
                id="rec-grand-total"
                value={activeDraft.declaredGrandTotalPkr}
                onChange={(val) =>
                  setDraft((prev) => ({ ...prev, declaredGrandTotalPkr: val }))
                }
              />
            </FormField>
          </div>

          <ReceiptItemTable
            rows={activeDraft.rows}
            onChangeRow={updateRow}
            onRemoveRow={removeRow}
          />
        </section>
      )}

      {/* Step 3: Three Independent Audit Layers */}
      {step === 3 && (
        <div className="space-y-4">
          <ArithmeticCheckCard
            audit={audit}
            confirmedDuplicates={confirmedDuplicates}
            onToggleDuplicateConfirm={(name) =>
              setConfirmedDuplicates((prev) => ({
                ...prev,
                [name]: !prev[name],
              }))
            }
          />
          <ShelfPriceComparison
            shelfFileCount={files.filter((f) => f.kind === 'shelf').length}
            demoItems={demoMode ? DEMO_SHELF_EVIDENCE : []}
          />
          <OfficialPriceComparison />
        </div>
      )}

      {/* Step 4: Audit Report */}
      {step === 4 && (
        <div className="space-y-4">
          <AuditSummary
            storeName={activeDraft.storeName}
            receiptDate={activeDraft.receiptDate}
            audit={audit}
          />
          <ArithmeticCheckCard
            audit={audit}
            confirmedDuplicates={confirmedDuplicates}
            onToggleDuplicateConfirm={(name) =>
              setConfirmedDuplicates((prev) => ({
                ...prev,
                [name]: !prev[name],
              }))
            }
          />
          <ComplaintDraftPreview
            storeName={activeDraft.storeName}
            receiptDate={activeDraft.receiptDate}
            audit={audit}
          />
        </div>
      )}

      <div className="flex items-center justify-between">
        <button
          type="button"
          disabled={step === 1}
          onClick={() => setStep((s) => Math.max(1, s - 1))}
          className="inline-flex min-h-11 items-center rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-medium text-[#0F172A] disabled:opacity-40"
        >
          {t.common.back}
        </button>
        <button
          type="button"
          disabled={step === 4}
          onClick={() => setStep((s) => Math.min(4, s + 1))}
          className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {t.common.next}
        </button>
      </div>
        </>
      )}
    </div>
  );
}
