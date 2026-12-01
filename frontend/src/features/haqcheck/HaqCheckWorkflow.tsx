import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Copy,
  FileCheck2,
  FileWarning,
  History,
  Link2,
  Loader2,
  Plus,
  Printer,
  Scale,
  ShieldAlert,
  Sparkles,
  Tag,
  Trash2,
  Upload,
} from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import {
  ApiError,
  haqcheckApi,
  type BackendAIStatus,
  type BackendComplaintDraft,
  type BackendEvidenceReportBundle,
  type BackendHaqReceipt,
  type BackendPurchasePreview,
} from '../../services/api';
import { PROVISIONAL_CITIES } from '../../types/domain';
import { validateEvidenceFile } from '../../utils/finance';

interface EditableLine {
  id: string;
  lineNumber: number;
  productName: string;
  brandName: string;
  quantity: string;
  unit: string;
  unitPricePkr: string;
  lineTotalPkr: string;
  discountPkr: string;
  taxPkr: string;
  priceBasis:
    | 'UNIT_PRICE_AND_TOTAL'
    | 'TOTAL_FOR_QUANTITY'
    | 'PRICE_PER_UNIT'
    | 'AMBIGUOUS'
    | 'UNKNOWN';
  isGrocery: boolean;
  reviewRequired: boolean;
  unreadableFields: string[];
  matchClassification: string;
  canonicalProductId: string | null;
}

function emptyLine(num: number): EditableLine {
  return {
    id: `line-${Date.now()}-${num}`,
    lineNumber: num,
    productName: '',
    brandName: '',
    quantity: '1',
    unit: 'kg',
    unitPricePkr: '0',
    lineTotalPkr: '0',
    discountPkr: '0',
    taxPkr: '0',
    priceBasis: 'UNIT_PRICE_AND_TOTAL',
    isGrocery: true,
    reviewRequired: false,
    unreadableFields: [],
    matchClassification: 'UNMATCHED',
    canonicalProductId: null,
  };
}

function pkrToMinor(val: string): number {
  const num = Number(String(val || '0').replace(/,/g, '').trim());
  if (!Number.isFinite(num) || num < 0) return 0;
  return Math.round(num * 100);
}

const STEPS = [
  { id: 1, label: '1. Upload & Consent' },
  { id: 2, label: '2. Review & Confirm' },
  { id: 3, label: '3. 3-Layer Audit & PBS' },
  { id: 4, label: '4. Report, Draft & Budget' },
] as const;

export function HaqCheckWorkflow() {
  const { effectivePrefs, demoMode, t } = useAppState();
  const [step, setStep] = useState<number>(1);
  const [aiStatus, setAiStatus] = useState<BackendAIStatus | null>(null);

  // Step 1: Upload & Consent
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [consentGranted, setConsentGranted] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [extractionMeta, setExtractionMeta] = useState<{
    model: string;
    durationMs: number;
    warnings: string[];
  } | null>(null);

  // Step 2: Editable Receipt Form
  const [storeLabel, setStoreLabel] = useState('');
  const [merchantBranch, setMerchantBranch] = useState('');
  const [receiptReference, setReceiptReference] = useState('');
  const [cityId, setCityId] = useState(effectivePrefs.cityId || 'lahore');
  const [receiptDate, setReceiptDate] = useState(new Date().toISOString().slice(0, 10));
  const [taxBasis, setTaxBasis] = useState<'exclusive' | 'inclusive' | 'unknown'>('exclusive');
  const [discountPkr, setDiscountPkr] = useState('0');
  const [taxPkr, setTaxPkr] = useState('0');
  const [additionalChargesPkr, setAdditionalChargesPkr] = useState('0');
  const [grandTotalPkr, setGrandTotalPkr] = useState('0');
  const [documentType, setDocumentType] = useState<
    'manual' | 'printed_receipt' | 'handwritten_receipt' | 'unknown'
  >('manual');
  const [unreadableFields, setUnreadableFields] = useState<string[]>([]);
  const [lines, setLines] = useState<EditableLine[]>([emptyLine(1)]);

  // Persisted receipt, audit, shelf, complaint, purchase
  const [activeReceipt, setActiveReceipt] = useState<BackendHaqReceipt | null>(null);
  const [reportBundle, setReportBundle] = useState<BackendEvidenceReportBundle | null>(null);
  const [complaintDraft, setComplaintDraft] = useState<BackendComplaintDraft | null>(null);
  const [complaintLang, setComplaintLang] = useState<'en' | 'ur'>('en');
  const [purchasePreview, setPurchasePreview] = useState<BackendPurchasePreview | null>(null);
  const [ackDuplicates, setAckDuplicates] = useState(false);
  const [receiptHistory, setReceiptHistory] = useState<BackendHaqReceipt[]>([]);

  // Optional Layer 2 Shelf Comparison form
  const [shelfItemId, setShelfItemId] = useState('');
  const [shelfPricePkr, setShelfPricePkr] = useState('');
  const [shelfProductName, setShelfProductName] = useState('');
  const [shelfCompatibleConfirmed, setShelfCompatibleConfirmed] = useState(false);

  // Status feedback
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    haqcheckApi
      .getAiStatus(controller.signal)
      .then(setAiStatus)
      .catch(() => setAiStatus(null));
    haqcheckApi
      .listReceipts()
      .then(setReceiptHistory)
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleSelectImage = (file: File | null) => {
    setError(null);
    setNotice(null);
    if (!file) return;
    if (file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')) {
      setError(
        'PDF receipt extraction is deferred in this version. Please upload a JPEG, PNG, or WEBP photo or continue with manual entry.'
      );
      return;
    }
    const check = validateEvidenceFile(file);
    if (!check.valid) {
      setError(check.error);
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(typeof URL.createObjectURL === 'function' ? URL.createObjectURL(file) : null);
  };

  const handleRemoveImage = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setSelectedFile(null);
  };

  const handleExtractWithGemini = async () => {
    if (!selectedFile) {
      setError('Select a JPEG, PNG, or WEBP receipt photograph first.');
      return;
    }
    if (!consentGranted) {
      setError(
        'Please confirm explicit privacy consent before sending your receipt image to Gemini AI.'
      );
      return;
    }
    setExtracting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await haqcheckApi.extractReceiptImage(selectedFile, true);
      const ex = res.extracted;
      setStoreLabel(ex.merchant_name || '');
      setMerchantBranch(ex.merchant_branch || '');
      setReceiptReference(ex.receipt_reference || '');
      if (ex.receipt_date && /^\d{4}-\d{2}-\d{2}$/.test(ex.receipt_date)) {
        setReceiptDate(ex.receipt_date);
      }
      if (ex.city) {
        const matchCity = PROVISIONAL_CITIES.find(
          (c) => c.nameEn.toLowerCase() === ex.city?.toLowerCase()
        );
        if (matchCity) setCityId(matchCity.id);
      }
      setDiscountPkr(ex.printed_discount || '0');
      setTaxPkr(ex.printed_tax || '0');
      setAdditionalChargesPkr(ex.printed_additional_charges || '0');
      setGrandTotalPkr(ex.printed_grand_total || '0');
      setDocumentType(
        ex.document_type === 'printed_receipt' || ex.document_type === 'handwritten_receipt'
          ? ex.document_type
          : 'unknown'
      );
      setUnreadableFields(ex.unreadable_fields || []);
      const mapped: EditableLine[] = (ex.items || []).map((it, idx) => {
        const pm = res.product_matches.find((m) => m.line_number === it.line_number);
        return {
          id: `ext-${Date.now()}-${idx}`,
          lineNumber: it.line_number || idx + 1,
          productName: it.product_name_candidate || it.original_product_text,
          brandName: it.brand_candidate || '',
          quantity: it.purchase_quantity || it.package_quantity || '1',
          unit: it.purchase_unit || it.package_unit || 'unit',
          unitPricePkr: it.unit_price || '0',
          lineTotalPkr: it.printed_line_total || '0',
          discountPkr: it.line_discount || '0',
          taxPkr: it.line_tax || '0',
          priceBasis:
            (it.price_basis as EditableLine['priceBasis']) || 'UNKNOWN',
          isGrocery: true,
          reviewRequired: true,
          unreadableFields: it.unreadable_fields || [],
          matchClassification: pm?.match_classification || 'UNMATCHED',
          canonicalProductId: pm?.canonical_product_id || null,
        };
      });
      setLines(mapped.length > 0 ? mapped : [emptyLine(1)]);
      setExtractionMeta({
        model: res.model_used,
        durationMs: res.duration_ms,
        warnings: res.warnings || [],
      });
      setNotice(
        `Extracted ${mapped.length} item(s) using ${res.model_used} (${res.duration_ms} ms). Please review every field carefully before confirming.`
      );
      setStep(2);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'AI extraction failed. You can proceed with manual receipt entry below.'
      );
    } finally {
      setExtracting(false);
    }
  };

  const buildPayload = () => ({
    store_label: storeLabel.trim() || 'Unnamed Store',
    merchant_branch: merchantBranch.trim() || null,
    receipt_reference: receiptReference.trim() || null,
    city_id: cityId,
    receipt_date: receiptDate,
    currency: 'PKR',
    discount_total_minor: pkrToMinor(discountPkr),
    tax_total_minor: pkrToMinor(taxPkr),
    additional_charges_minor: pkrToMinor(additionalChargesPkr),
    grand_total_minor: pkrToMinor(grandTotalPkr),
    document_type: documentType,
    tax_basis: taxBasis,
    extraction_status: extractionMeta ? 'extracted' : 'manual',
    unreadable_fields: unreadableFields,
    extraction_warnings: extractionMeta?.warnings || [],
    items: lines.map((l, idx) => ({
      line_number: idx + 1,
      original_product_name: l.productName.trim() || `Item ${idx + 1}`,
      brand_name: l.brandName.trim() || null,
      canonical_product_id: l.canonicalProductId,
      quantity: Number(l.quantity) > 0 ? Number(l.quantity) : 1,
      unit: l.unit.trim() || 'unit',
      unit_price_minor: pkrToMinor(l.unitPricePkr),
      line_total_minor: pkrToMinor(l.lineTotalPkr),
      discount_minor: pkrToMinor(l.discountPkr),
      tax_minor: pkrToMinor(l.taxPkr),
      price_basis: l.priceBasis,
      is_grocery: l.isGrocery,
      review_required: l.reviewRequired,
      unreadable_fields: l.unreadableFields,
    })),
  });

  const handleSaveAndConfirm = async () => {
    if (!storeLabel.trim()) {
      setError('Please enter a merchant / store name before confirming.');
      return;
    }
    if (lines.length === 0 || !lines.some((l) => l.productName.trim())) {
      setError('Please enter at least one receipt item.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      let rec: BackendHaqReceipt;
      if (activeReceipt) {
        rec = await haqcheckApi.updateReceipt(activeReceipt.id, buildPayload());
      } else {
        rec = await haqcheckApi.createReceipt(buildPayload());
      }
      const confirmed = await haqcheckApi.confirmReceipt(rec.id);
      setActiveReceipt(confirmed);
      if (confirmed.items.length > 0 && !shelfItemId) {
        setShelfItemId(confirmed.items[0].id);
        setShelfProductName(confirmed.items[0].original_product_name);
      }
      const list = await haqcheckApi.listReceipts();
      setReceiptHistory(list);
      setNotice(
        'Receipt confirmed (no budget deducted yet). You can now run the 3-layer HaqCheck audit.'
      );
      setStep(3);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to confirm receipt.');
    } finally {
      setBusy(false);
    }
  };

  const handleAttachShelfComparison = async () => {
    if (!activeReceipt || !shelfItemId || !shelfPricePkr) {
      setError('Select a receipt item and enter the displayed shelf price first.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await haqcheckApi.shelfCompare(activeReceipt.id, {
        receipt_item_id: shelfItemId,
        store_label: activeReceipt.store_label,
        merchant_branch: activeReceipt.merchant_branch,
        observation_date: activeReceipt.receipt_date,
        product_name: shelfProductName || 'Matched Item',
        displayed_price_minor: pkrToMinor(shelfPricePkr),
        compatibility_confirmed: shelfCompatibleConfirmed,
      });
      setNotice('Shelf-price evidence recorded. Run the 3-layer audit to include it in your report.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to compare shelf price.');
    } finally {
      setBusy(false);
    }
  };

  const handleRunAudit = async () => {
    if (!activeReceipt) {
      setError('Confirm a receipt in Step 2 before running the audit.');
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const bundle = await haqcheckApi.auditReceipt(activeReceipt.id);
      setReportBundle(bundle);
      const preview = await haqcheckApi.getPurchasePreview(activeReceipt.id);
      setPurchasePreview(preview);
      const refreshed = await haqcheckApi.getReceipt(activeReceipt.id);
      setActiveReceipt(refreshed);
      setNotice(
        'Three-layer HaqCheck audit and separate PBS benchmark completed (no budget deducted yet).'
      );
      setStep(4);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Audit execution failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateComplaint = async () => {
    if (!activeReceipt) return;
    setBusy(true);
    setError(null);
    try {
      const draft = await haqcheckApi.createComplaintDraft(activeReceipt.id, complaintLang);
      setComplaintDraft(draft);
      setNotice('Factual complaint draft generated for your review (NOT submitted automatically).');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not generate complaint draft.');
    } finally {
      setBusy(false);
    }
  };

  const handleRecordPurchase = async () => {
    if (!activeReceipt) return;
    setBusy(true);
    setError(null);
    try {
      const key = `haqcheck-receipt-${activeReceipt.id}`;
      const res = await haqcheckApi.recordPurchase(activeReceipt.id, {
        idempotency_key: key,
        acknowledge_potential_duplicates: ackDuplicates,
      });
      const preview = await haqcheckApi.getPurchasePreview(activeReceipt.id);
      setPurchasePreview(preview);
      const refreshed = await haqcheckApi.getReceipt(activeReceipt.id);
      setActiveReceipt(refreshed);
      setNotice(
        `Purchase recorded (${String(res.confirmed_total_pkr || '')} PKR). Remaining grocery budget: PKR ${String(res.remaining_budget_pkr ?? 'N/A')}.`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to record confirmed purchase.');
    } finally {
      setBusy(false);
    }
  };

  const handleLinkPurchase = async (purchaseId: string) => {
    if (!activeReceipt) return;
    setBusy(true);
    setError(null);
    try {
      await haqcheckApi.linkPurchase(activeReceipt.id, purchaseId);
      const preview = await haqcheckApi.getPurchasePreview(activeReceipt.id);
      setPurchasePreview(preview);
      const refreshed = await haqcheckApi.getReceipt(activeReceipt.id);
      setActiveReceipt(refreshed);
      setNotice('Receipt linked to existing purchase with zero additional budget deduction.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to link receipt to purchase.');
    } finally {
      setBusy(false);
    }
  };

  const copyText = (text: string, label: string) => {
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(() => setNotice(`${label} copied to clipboard.`));
    }
  };

  if (demoMode) {
    return (
      <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Demo Mode is active. Disable Demo Mode in the top bar to upload real receipts, invoke Gemini multimodal extraction, and save private household audits.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* AI Availability Status Bar (non-sensitive metadata only) */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-xs">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[#16A34A]" aria-hidden="true" />
          <span className="font-semibold text-[#0F172A]">Gemini Multimodal Status:</span>
          <span
            className={`rounded-full px-2.5 py-0.5 font-semibold ${
              aiStatus?.multimodal_available
                ? 'bg-[#DCFCE7] text-[#14532D]'
                : 'bg-amber-100 text-amber-900'
            }`}
          >
            {aiStatus ? `${aiStatus.availability} (${aiStatus.model})` : 'Checking...'}
          </span>
        </div>
        <span className="text-[#64748B]">
          Manual receipt entry is always available • Raw photos are never persisted
        </span>
      </div>

      {/* Stepper */}
      <nav aria-label="HaqCheck 2.0 steps" className="flex gap-1.5 overflow-x-auto pb-1">
        {STEPS.map((s) => (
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

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-[#DC2626]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-xl border border-[#BBF7D0] bg-[#DCFCE7] px-4 py-3 text-xs font-medium text-[#14532D]"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {/* STEP 1: Upload, Preview, Privacy Notice & Consent */}
      {step === 1 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#0F172A]">
              Step 1: Upload Receipt Photo or Enter Manually
            </h2>
            <button
              type="button"
              onClick={() => setStep(2)}
              className="min-h-11 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 text-xs font-semibold text-[#0F172A] hover:bg-slate-100"
            >
              Skip to Manual Entry
            </button>
          </div>

          {/* Privacy Notice & Explicit Consent */}
          <div className="space-y-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
            <div className="flex items-start gap-2">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#D97706]" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-semibold">External AI Processing & Privacy Notice</p>
                <p>
                  When you click <strong>Extract with Gemini</strong>, your EXIF-stripped image is transmitted to Google Gemini for structured text extraction. Raw images are NOT saved on Rashan360 servers and private receipts are NEVER shared publicly.
                </p>
                <p className="font-medium">
                  Before uploading, please crop or hide card numbers, phone numbers, CNIC numbers, personal addresses, and loyalty IDs.
                </p>
              </div>
            </div>
            <label className="flex cursor-pointer items-center gap-2 pt-1 font-semibold">
              <input
                type="checkbox"
                checked={consentGranted}
                onChange={(e) => setConsentGranted(e.target.checked)}
                className="h-4 w-4 rounded border-amber-400 text-[#14532D]"
              />
              <span>
                I consent to sending this receipt image to Google Gemini for one-time structured extraction.
              </span>
            </label>
          </div>

          {/* Upload / Mobile Camera Capture Controls */}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border-2 border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-4 text-center hover:border-[#16A34A]">
              <Upload className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
              <span className="text-xs font-semibold text-[#0F172A]">Upload Receipt Photo</span>
              <span className="text-[11px] text-[#64748B]">JPEG, PNG, or WEBP (max 10 MB)</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                onChange={(e) => handleSelectImage(e.target.files?.[0] || null)}
              />
            </label>

            <label className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border-2 border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-4 text-center hover:border-[#16A34A]">
              <Camera className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
              <span className="text-xs font-semibold text-[#0F172A]">Capture with Camera</span>
              <span className="text-[11px] text-[#64748B]">
                One-shot mobile camera capture (printed or handwritten)
              </span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                className="sr-only"
                onChange={(e) => handleSelectImage(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          {selectedFile && (
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
              <div className="flex items-center gap-3">
                {previewUrl && (
                  <img
                    src={previewUrl}
                    alt="Selected receipt preview"
                    className="h-20 w-20 rounded-lg border border-slate-200 object-cover"
                  />
                )}
                <div className="text-xs">
                  <p className="font-semibold text-[#0F172A]">{selectedFile.name}</p>
                  <p className="text-[#64748B]">
                    {(selectedFile.size / 1024).toFixed(1)} KB • {selectedFile.type}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleRemoveImage}
                  className="inline-flex min-h-11 items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-[#DC2626]"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Remove
                </button>
                <button
                  type="button"
                  disabled={extracting || !consentGranted}
                  onClick={handleExtractWithGemini}
                  className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-4 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {extracting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Extracting with Gemini...
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-4 w-4" aria-hidden="true" />
                      Extract with Gemini
                    </>
                  )}
                </button>
              </div>
            </div>
          )}
        </section>
      )}

      {/* STEP 2: Editable Receipt Review & Confirmation */}
      {step === 2 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#0F172A]">
                Step 2: Review & Confirm Extracted Receipt Fields
              </h2>
              <p className="text-xs text-[#64748B]">
                Verify every quantity, unit price, and product match. Confirmation does NOT deduct your grocery budget.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setLines((prev) => [...prev, emptyLine(prev.length + 1)])}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-[#14532D] bg-white px-3.5 text-xs font-semibold text-[#14532D]"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add Item Row
            </button>
          </div>

          {unreadableFields.length > 0 && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <FileWarning className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                <strong>Unreadable / flagged fields:</strong> {unreadableFields.join(', ')}. Please verify before confirming.
              </span>
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Merchant / Store Name *</span>
              <input
                type="text"
                value={storeLabel}
                onChange={(e) => setStoreLabel(e.target.value)}
                placeholder="e.g. Al-Fatah / Local Kiryana"
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Branch (optional)</span>
              <input
                type="text"
                value={merchantBranch}
                onChange={(e) => setMerchantBranch(e.target.value)}
                placeholder="e.g. DHA Phase 5"
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>{t.common.city}</span>
              <select
                value={cityId}
                onChange={(e) => setCityId(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
              >
                {PROVISIONAL_CITIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nameEn}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Receipt Date</span>
              <input
                type="date"
                value={receiptDate}
                onChange={(e) => setReceiptDate(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Printed Grand Total (PKR) *</span>
              <input
                type="number"
                min="0"
                step="0.01"
                value={grandTotalPkr}
                onChange={(e) => setGrandTotalPkr(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm font-semibold"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Discount (PKR)</span>
              <input
                type="number"
                min="0"
                step="0.01"
                value={discountPkr}
                onChange={(e) => setDiscountPkr(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Tax (PKR)</span>
              <input
                type="number"
                min="0"
                step="0.01"
                value={taxPkr}
                onChange={(e) => setTaxPkr(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Additional Charges (PKR)</span>
              <input
                type="number"
                min="0"
                step="0.01"
                value={additionalChargesPkr}
                onChange={(e) => setAdditionalChargesPkr(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] px-3 text-sm"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-[#0F172A]">
              <span>Tax Basis</span>
              <select
                value={taxBasis}
                onChange={(e) => setTaxBasis(e.target.value as 'exclusive' | 'inclusive' | 'unknown')}
                className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
              >
                <option value="exclusive">Tax-Exclusive (added to subtotal)</option>
                <option value="inclusive">Tax-Inclusive (already in item prices)</option>
                <option value="unknown">Unknown / Unclear</option>
              </select>
            </label>
          </div>

          {/* Editable Line Items */}
          <div className="space-y-2.5 overflow-x-auto">
            {lines.map((line, idx) => (
              <div
                key={line.id}
                className="grid gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:grid-cols-12"
              >
                <input
                  type="text"
                  aria-label={`Line ${idx + 1} product`}
                  value={line.productName}
                  onChange={(e) =>
                    setLines((prev) =>
                      prev.map((r) => (r.id === line.id ? { ...r, productName: e.target.value } : r))
                    )
                  }
                  placeholder="Product name (e.g. Sugar / Cheeni)"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs sm:col-span-3"
                />
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  aria-label={`Line ${idx + 1} quantity`}
                  value={line.quantity}
                  onChange={(e) =>
                    setLines((prev) =>
                      prev.map((r) => (r.id === line.id ? { ...r, quantity: e.target.value } : r))
                    )
                  }
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs sm:col-span-1"
                />
                <input
                  type="text"
                  aria-label={`Line ${idx + 1} unit`}
                  value={line.unit}
                  onChange={(e) =>
                    setLines((prev) =>
                      prev.map((r) => (r.id === line.id ? { ...r, unit: e.target.value } : r))
                    )
                  }
                  placeholder="kg/L/unit"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs sm:col-span-1"
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  aria-label={`Line ${idx + 1} unit price PKR`}
                  value={line.unitPricePkr}
                  onChange={(e) =>
                    setLines((prev) =>
                      prev.map((r) => (r.id === line.id ? { ...r, unitPricePkr: e.target.value } : r))
                    )
                  }
                  placeholder="Unit PKR"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs sm:col-span-2"
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  aria-label={`Line ${idx + 1} printed line total PKR`}
                  value={line.lineTotalPkr}
                  onChange={(e) =>
                    setLines((prev) =>
                      prev.map((r) => (r.id === line.id ? { ...r, lineTotalPkr: e.target.value } : r))
                    )
                  }
                  placeholder="Line Total PKR"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs sm:col-span-2"
                />
                <label className="flex items-center gap-1.5 text-[11px] font-medium text-[#0F172A] sm:col-span-2">
                  <input
                    type="checkbox"
                    checked={line.isGrocery}
                    onChange={(e) =>
                      setLines((prev) =>
                        prev.map((r) => (r.id === line.id ? { ...r, isGrocery: e.target.checked } : r))
                      )
                    }
                  />
                  Grocery
                </label>
                <button
                  type="button"
                  aria-label={`Remove line ${idx + 1}`}
                  onClick={() => setLines((prev) => prev.filter((r) => r.id !== line.id))}
                  className="inline-flex min-h-10 items-center justify-center rounded-lg border border-slate-200 bg-white text-[#DC2626] sm:col-span-1"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              disabled={busy}
              onClick={handleSaveAndConfirm}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[#14532D] px-5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileCheck2 className="h-4 w-4" />}
              Confirm Receipt Details
            </button>
          </div>
        </section>
      )}

      {/* STEP 3: Optional Shelf Price Evidence + Run 3-Layer Audit */}
      {step === 3 && (
        <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Step 3: Optional Shelf-Label Comparison & Run 3-Layer Audit
          </h2>

          {!activeReceipt ? (
            <p className="text-xs text-[#64748B]">
              Please confirm a receipt in Step 2 first.
            </p>
          ) : (
            <>
              <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
                <p className="font-semibold text-[#0F172A]">
                  Confirmed Receipt: {activeReceipt.store_label} ({activeReceipt.receipt_date}) — Printed Grand Total: PKR {activeReceipt.grand_total_pkr}
                </p>
                <p className="text-[#64748B]">
                  Status: {activeReceipt.lifecycle_status} • {activeReceipt.items.length} item(s) • Shelf evidences attached: {activeReceipt.shelf_evidence_count}
                </p>
              </div>

              {/* Optional Layer 2 Shelf Comparison */}
              <div className="space-y-3 rounded-xl border border-[#E2E8F0] p-4">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
                  <Tag className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                  <span>Optional Layer 2: Compare Against a Shelf Price Label</span>
                </div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <select
                    value={shelfItemId}
                    onChange={(e) => {
                      setShelfItemId(e.target.value);
                      const found = activeReceipt.items.find((i) => i.id === e.target.value);
                      if (found) setShelfProductName(found.original_product_name);
                    }}
                    className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
                  >
                    {activeReceipt.items.map((it) => (
                      <option key={it.id} value={it.id}>
                        Line {it.line_number}: {it.original_product_name} (PKR {it.unit_price_pkr}/{it.unit})
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={shelfPricePkr}
                    onChange={(e) => setShelfPricePkr(e.target.value)}
                    placeholder="Displayed shelf unit price (PKR)"
                    className="min-h-11 rounded-lg border border-[#E2E8F0] px-3 text-xs"
                  />
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleAttachShelfComparison}
                    className="min-h-11 rounded-lg border border-[#2563EB] bg-white px-3 text-xs font-semibold text-[#2563EB]"
                  >
                    Attach Shelf Comparison
                  </button>
                </div>
                <label className="flex items-center gap-2 text-xs text-[#0F172A]">
                  <input
                    type="checkbox"
                    checked={shelfCompatibleConfirmed}
                    onChange={(e) => setShelfCompatibleConfirmed(e.target.checked)}
                  />
                  I confirm this shelf label matches the exact product, brand, package size, store branch, and date.
                </label>
              </div>

              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRunAudit}
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[#14532D] px-5 text-xs font-semibold text-white disabled:opacity-50"
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Scale className="h-4 w-4" />}
                  Run 3-Layer HaqCheck Audit & PBS Benchmark
                </button>
              </div>
            </>
          )}
        </section>
      )}

      {/* STEP 4: Evidence Report, Complaint Draft, & Purchase Recording */}
      {step === 4 && reportBundle && (
        <div className="space-y-4">
          {/* Layer 1: Arithmetic */}
          <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Layer 1: Deterministic Arithmetic Audit
              </h3>
              <span className="rounded-full bg-[#F8FAFC] px-2.5 py-1 text-xs font-semibold text-[#0F172A]">
                {reportBundle.report.layer_1_arithmetic.status}
              </span>
            </div>
            <div className="grid gap-2 text-xs sm:grid-cols-4">
              <div className="rounded-lg bg-[#F8FAFC] p-2.5">
                <p className="text-[#64748B]">Expected Subtotal</p>
                <p className="font-semibold text-[#0F172A]">
                  PKR {reportBundle.report.layer_1_arithmetic.expected_subtotal_pkr}
                </p>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] p-2.5">
                <p className="text-[#64748B]">Expected Grand Total</p>
                <p className="font-semibold text-[#0F172A]">
                  PKR {reportBundle.report.layer_1_arithmetic.expected_grand_total_pkr || 'N/A'}
                </p>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] p-2.5">
                <p className="text-[#64748B]">Printed Grand Total</p>
                <p className="font-semibold text-[#0F172A]">
                  PKR {reportBundle.report.layer_1_arithmetic.printed_grand_total_pkr}
                </p>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] p-2.5">
                <p className="text-[#64748B]">Difference</p>
                <p className="font-semibold text-[#DC2626]">
                  PKR {reportBundle.report.layer_1_arithmetic.grand_total_difference_pkr || '0.00'}
                </p>
              </div>
            </div>
            <ul className="space-y-1.5 text-xs">
              {reportBundle.report.layer_1_arithmetic.findings.map((f, i) => (
                <li key={i} className="rounded-lg border border-[#E2E8F0] p-2.5">
                  <span className="font-semibold text-[#0F172A]">[{f.finding_type}]</span>{' '}
                  <span className="text-[#475569]">{f.explanation}</span>
                </li>
              ))}
            </ul>
          </section>

          {/* Layer 2 & Layer 3 */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="space-y-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Layer 2: Shelf-to-Checkout Price Audit
              </h3>
              {reportBundle.report.layer_2_shelf_price.length === 0 ? (
                <p className="text-xs text-[#64748B]">
                  No shelf-label photograph was attached for this receipt.
                </p>
              ) : (
                reportBundle.report.layer_2_shelf_price.map((s, i) => (
                  <div key={i} className="rounded-lg border border-[#E2E8F0] p-3 text-xs">
                    <p className="font-semibold text-[#0F172A]">{s.outcome}</p>
                    <p className="text-[#475569]">{s.explanation}</p>
                  </div>
                ))
              )}
            </section>

            <section className="space-y-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-5">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Layer 3: Verified Official Notified-Price Check
              </h3>
              {reportBundle.report.layer_3_notified_price.map((n, i) => (
                <div key={i} className="rounded-lg border border-[#E2E8F0] p-3 text-xs">
                  <p className="font-semibold text-[#0F172A]">
                    {n.product_name} — {n.outcome}
                  </p>
                  <p className="text-[#475569]">{n.explanation}</p>
                </div>
              ))}
            </section>
          </div>

          {/* Separate PBS Statistical Benchmark */}
          <section className="space-y-2.5 rounded-2xl border border-blue-200 bg-blue-50/40 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Statistical Market Benchmark (PBS Weekly SPI)
              </h3>
              <span className="rounded-full bg-blue-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#2563EB]">
                NOT A LEGAL MAXIMUM
              </span>
            </div>
            <div className="space-y-2 text-xs">
              {reportBundle.report.separate_pbs_benchmark.items.map((p, i) => (
                <div key={i} className="rounded-lg border border-blue-100 bg-white p-3">
                  <p className="font-semibold text-[#0F172A]">
                    {p.product_name} — {p.classification}
                    {p.observation_date ? ` (PBS ${p.observation_date})` : ''}
                  </p>
                  <p className="text-[#475569]">{p.explanation}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Printable / Copyable Evidence Report + Complaint Draft */}
          <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Consumer Evidence Report & Optional Complaint Draft
              </h3>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => copyText(reportBundle.report.printable_text, 'Evidence report')}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] px-3 text-xs font-semibold text-[#0F172A]"
                >
                  <Copy className="h-3.5 w-3.5" />
                  Copy Report
                </button>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] px-3 text-xs font-semibold text-[#0F172A]"
                >
                  <Printer className="h-3.5 w-3.5" />
                  Print
                </button>
              </div>
            </div>
            <p className="text-[11px] text-[#64748B]">{reportBundle.report.aggregation_policy}</p>

            <div className="flex flex-wrap items-center gap-2 pt-2">
              <select
                value={complaintLang}
                onChange={(e) => setComplaintLang(e.target.value as 'en' | 'ur')}
                className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs"
              >
                <option value="en">English Draft</option>
                <option value="ur">Urdu Draft (اردو)</option>
              </select>
              <button
                type="button"
                disabled={busy}
                onClick={handleGenerateComplaint}
                className="min-h-10 rounded-lg bg-[#0F172A] px-3.5 text-xs font-semibold text-white"
              >
                Prepare Factual Complaint Draft (Draft Only)
              </button>
            </div>

            {complaintDraft && (
              <div className="space-y-2 rounded-xl border border-slate-200 bg-[#F8FAFC] p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#0F172A]">{complaintDraft.draft_title}</span>
                  <button
                    type="button"
                    onClick={() => copyText(complaintDraft.draft_body, 'Complaint draft')}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-[#14532D]"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    Copy Draft
                  </button>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-xs text-[#334155]">
                  {complaintDraft.draft_body}
                </pre>
                <p className="text-[11px] text-[#64748B]">{complaintDraft.disclaimer}</p>
              </div>
            )}
          </section>

          {/* Optional Record as Grocery Purchase */}
          {purchasePreview && (
            <section className="space-y-3 rounded-2xl border border-[#BBF7D0] bg-[#DCFCE7]/30 p-5">
              <h3 className="text-sm font-semibold text-[#14532D]">
                Optional: Record as Confirmed Grocery Purchase
              </h3>
              <div className="grid gap-2 text-xs sm:grid-cols-4">
                <div className="rounded-lg bg-white p-2.5">
                  <p className="text-[#64748B]">Receipt Total</p>
                  <p className="font-semibold">PKR {purchasePreview.receipt_grand_total_pkr}</p>
                </div>
                <div className="rounded-lg bg-white p-2.5">
                  <p className="text-[#64748B]">Grocery Spending</p>
                  <p className="font-semibold text-[#14532D]">
                    PKR {purchasePreview.confirmed_grocery_spending_pkr}
                  </p>
                </div>
                <div className="rounded-lg bg-white p-2.5">
                  <p className="text-[#64748B]">Current Remaining Budget</p>
                  <p className="font-semibold">
                    {purchasePreview.current_remaining_budget_pkr
                      ? `PKR ${purchasePreview.current_remaining_budget_pkr}`
                      : 'No active budget'}
                  </p>
                </div>
                <div className="rounded-lg bg-white p-2.5">
                  <p className="text-[#64748B]">Projected After Confirm</p>
                  <p className="font-semibold">
                    {purchasePreview.projected_remaining_budget_pkr
                      ? `PKR ${purchasePreview.projected_remaining_budget_pkr}`
                      : 'N/A'}
                  </p>
                </div>
              </div>

              {purchasePreview.duplicate_candidates.length > 0 && (
                <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                  <p className="font-semibold">Potential Duplicate Purchase Detected</p>
                  {purchasePreview.duplicate_candidates.map((d) => (
                    <div key={d.purchase_id} className="flex flex-wrap items-center justify-between gap-2">
                      <span>
                        Existing purchase on {d.purchase_date} for PKR {d.confirmed_total_pkr} ({d.match_signals.join(', ')})
                      </span>
                      <button
                        type="button"
                        onClick={() => handleLinkPurchase(d.purchase_id)}
                        className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-[#14532D] px-3 text-xs font-semibold text-white"
                      >
                        <Link2 className="h-3.5 w-3.5" />
                        Link Without Double Deducting
                      </button>
                    </div>
                  ))}
                  <label className="flex items-center gap-2 pt-1">
                    <input
                      type="checkbox"
                      checked={ackDuplicates}
                      onChange={(e) => setAckDuplicates(e.target.checked)}
                    />
                    <span>I reviewed the match above and still want to record a separate purchase.</span>
                  </label>
                </div>
              )}

              {purchasePreview.already_linked_purchase_id ? (
                <p className="text-xs font-semibold text-[#14532D]">
                  Linked to confirmed purchase ({purchasePreview.already_linked_purchase_id}). Duplicate budget deduction is blocked.
                </p>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRecordPurchase}
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[#14532D] px-5 text-xs font-semibold text-white disabled:opacity-50"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Confirm & Record Grocery Purchase (PKR {purchasePreview.confirmed_grocery_spending_pkr})
                </button>
              )}
            </section>
          )}
        </div>
      )}

      {/* Receipt History */}
      {receiptHistory.length > 0 && (
        <section className="space-y-2.5 rounded-2xl border border-[#E2E8F0] bg-white p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#0F172A]">
            <History className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
            <span>Your Private Receipt History ({receiptHistory.length})</span>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {receiptHistory.slice(0, 6).map((r) => (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div>
                  <span className="font-semibold text-[#0F172A]">{r.store_label}</span>
                  <span className="text-[#64748B]">
                    {' '}• {r.receipt_date} • PKR {r.grand_total_pkr} • {r.lifecycle_status}
                  </span>
                </div>
                {r.linked_purchase_id && (
                  <span className="rounded-full bg-[#DCFCE7] px-2 py-0.5 text-[11px] font-semibold text-[#14532D]">
                    Purchase Recorded
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
