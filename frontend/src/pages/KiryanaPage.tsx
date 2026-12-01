import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  Camera,
  CheckCircle2,
  ClipboardPaste,
  FileText,
  MessageSquare,
  PenLine,
  Plus,
  Save,
  Trash2,
} from 'lucide-react';
import {
  DataSourceBadge,
  EmptyState,
  PageHeader,
} from '../components/shared/StatusComponents';
import { DateInput, FileUpload, FormField } from '../components/ui/FormControls';
import { useAppState } from '../context/AppStateContext';
import { DEMO_KIRYANA_QUOTATION } from '../data/demoFixtures';
import { QuotationStatusBadge } from '../features/compare/RetailCards';
import {
  api,
  haqcheckApi,
  type BackendQuotationItemIn,
  type BackendQuotationOut,
} from '../services/api';
import { PROVISIONAL_CITIES } from '../types/domain';
import { validateEvidenceFile } from '../utils/finance';

const ENTRY_MODES = [
  { id: 'manual_entry', label: 'Manual Entry', icon: PenLine },
  { id: 'whatsapp_quotation', label: 'Paste Quotation Text', icon: ClipboardPaste },
  { id: 'shop_price_board', label: 'Shop Price Board Photo', icon: Camera },
  { id: 'handwritten_quotation', label: 'Handwritten / WhatsApp Image', icon: MessageSquare },
] as const;

type EntryModeId = (typeof ENTRY_MODES)[number]['id'];
type PriceBasis = 'TOTAL_FOR_QUANTITY' | 'PRICE_PER_UNIT' | 'UNKNOWN';

interface EditableRow {
  id: string;
  productName: string;
  brand: string;
  quantity: string;
  unit: string;
  quotedPricePkr: string;
  priceBasis: PriceBasis;
  canonicalProductId: string | null;
  matchClassification: string;
  needsClarification: boolean;
  clarificationReason: string | null;
  notes: string;
}

function emptyRow(idx: number): EditableRow {
  return {
    id: `k-row-${Date.now()}-${idx}`,
    productName: '',
    brand: '',
    quantity: '1',
    unit: 'kg',
    quotedPricePkr: '',
    priceBasis: 'TOTAL_FOR_QUANTITY',
    canonicalProductId: null,
    matchClassification: 'UNMATCHED',
    needsClarification: false,
    clarificationReason: null,
    notes: '',
  };
}

export function KiryanaPage() {
  const {
    effectivePrefs,
    demoMode,
    kiryanaDrafts,
    saveKiryanaDraft,
    deleteKiryanaDraft,
    t,
  } = useAppState();

  const [entryMode, setEntryMode] = useState<EntryModeId>('manual_entry');
  const [shopName, setShopName] = useState('');
  const [cityId, setCityId] = useState(effectivePrefs.cityId || 'lahore');
  const [neighborhood, setNeighborhood] = useState('');
  const [quotationDate, setQuotationDate] = useState(
    new Date().toISOString().slice(0, 10)
  );
  const [expiryDate, setExpiryDate] = useState('');
  const [shareConsent, setShareConsent] = useState(false);
  const [pastedText, setPastedText] = useState('');
  const [rows, setRows] = useState<EditableRow[]>([emptyRow(1)]);

  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const [stagedFileName, setStagedFileName] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [aiImageConsent, setAiImageConsent] = useState(false);

  const [savedQuotations, setSavedQuotations] = useState<BackendQuotationOut[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Revoke temporary object URL on unmount or change (file security rule)
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const loadQuotations = async () => {
    try {
      const list = await api.fetchQuotations();
      setSavedQuotations(list);
    } catch {
      // Backend offline fallback: keep current state
    }
  };

  useEffect(() => {
    if (demoMode) return;
    let active = true;
    api
      .fetchQuotations()
      .then((list) => {
        if (active) setSavedQuotations(list);
      })
      .catch(() => {
        // Offline / local fallback
      });
    return () => {
      active = false;
    };
  }, [demoMode]);

  const handleFile = (file: File) => {
    const check = validateEvidenceFile(file);
    if (!check.valid) {
      setError(check.error);
      return;
    }
    setError(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
    setStagedFile(file);
    setStagedFileName(file.name);
  };

  const handleExtractQuotationImage = async () => {
    if (!stagedFile) {
      setError('Select a quotation image first.');
      return;
    }
    if (!aiImageConsent) {
      setError('Please confirm consent before sending the quotation image to Gemini AI.');
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const res = await haqcheckApi.extractQuotationImage(stagedFile, true);
      if (res.extracted.shop_name && !shopName) {
        setShopName(res.extracted.shop_name);
      }
      if (res.extracted.quotation_date && /^\d{4}-\d{2}-\d{2}$/.test(res.extracted.quotation_date)) {
        setQuotationDate(res.extracted.quotation_date);
      }
      if (res.extracted.validity_end && /^\d{4}-\d{2}-\d{2}$/.test(res.extracted.validity_end)) {
        setExpiryDate(res.extracted.validity_end);
      }
      const mapped: EditableRow[] = (res.extracted.items || []).map((it, idx) => {
        const pm = res.product_matches.find((m) => m.line_number === it.line_number);
        return {
          id: `img-${Date.now()}-${idx}`,
          productName: it.product_name_candidate || it.original_product_text,
          brand: it.brand_candidate || '',
          quantity: it.package_quantity || '1',
          unit: it.package_unit || 'kg',
          quotedPricePkr: it.quoted_price || '',
          priceBasis: it.price_basis || 'UNKNOWN',
          canonicalProductId: pm?.canonical_product_id || null,
          matchClassification: pm?.match_classification || 'UNMATCHED',
          needsClarification: it.price_basis === 'UNKNOWN' || it.unreadable_fields.length > 0,
          clarificationReason:
            it.unreadable_fields.length > 0
              ? `Unreadable fields: ${it.unreadable_fields.join(', ')}`
              : it.price_basis === 'UNKNOWN'
                ? 'Confirm price basis (total vs. per unit).'
                : null,
          notes: it.offer_conditions || '',
        };
      });
      if (mapped.length > 0) {
        setRows(mapped);
        setNotice(
          `Extracted ${mapped.length} item(s) via ${res.model_used} (USER_REPORTED_QUOTATION). Review and confirm before saving.`
        );
      } else {
        setNotice('No items were detected in the image. You can enter them manually below.');
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Quotation image extraction failed. Please enter items manually below.'
      );
    } finally {
      setBusy(false);
    }
  };

  const handleParseText = async () => {
    if (!pastedText.trim()) {
      setError('Paste one or more quotation lines first (e.g. "Cheeni 2 kg - Rs 340").');
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const candidates = await api.parseQuotationText(pastedText);
      const mapped: EditableRow[] = candidates.map((c, idx) => ({
        id: `parsed-${Date.now()}-${idx}`,
        productName: c.product_name,
        brand: '',
        quantity: c.quantity ?? '1',
        unit: c.unit ?? 'kg',
        quotedPricePkr: c.quoted_price_pkr ?? '',
        priceBasis: c.price_basis,
        canonicalProductId: c.canonical_product_id,
        matchClassification: c.match_classification,
        needsClarification: c.needs_clarification,
        clarificationReason: c.clarification_reason,
        notes: '',
      }));
      if (mapped.length > 0) {
        setRows(mapped);
        setNotice(
          `Parsed ${mapped.length} line(s). Review price basis and product mappings before confirming.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to parse quotation text.');
    } finally {
      setBusy(false);
    }
  };

  const updateRow = (id: string, patch: Partial<EditableRow>) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.id !== id) return r;
        const next = { ...r, ...patch };
        if (next.priceBasis !== 'UNKNOWN' && next.needsClarification && next.clarificationReason?.includes('price basis')) {
          next.needsClarification = false;
          next.clarificationReason = null;
        }
        return next;
      })
    );
  };

  const buildPayloadItems = (): BackendQuotationItemIn[] | null => {
    const out: BackendQuotationItemIn[] = [];
    for (const r of rows) {
      if (!r.productName.trim()) continue;
      const qty = Number(r.quantity);
      const pricePkr = Number(r.quotedPricePkr);
      if (!Number.isFinite(qty) || qty <= 0) {
        setError(`Invalid quantity for "${r.productName}".`);
        return null;
      }
      if (!Number.isFinite(pricePkr) || pricePkr < 0) {
        setError(`Invalid price for "${r.productName}".`);
        return null;
      }
      out.push({
        original_product_name: r.productName.trim(),
        brand_name: r.brand.trim() || null,
        canonical_product_id: r.canonicalProductId || null,
        quantity: qty,
        unit: r.unit.trim() || 'kg',
        quoted_price_minor: Math.round(pricePkr * 100),
        price_basis: r.priceBasis,
        notes: r.notes.trim() || null,
      });
    }
    if (out.length === 0) {
      setError('Add at least one grocery item with name, quantity, and price.');
      return null;
    }
    return out;
  };

  const handleSaveQuotation = async (autoConfirm: boolean) => {
    if (demoMode) {
      setError('Disable Demo Mode to save private Kiryana quotations.');
      return;
    }
    if (!shopName.trim()) {
      setError('Please enter a local shop name or label (e.g. "My Neighborhood Kiryana").');
      return;
    }
    const items = buildPayloadItems();
    if (!items) {
      // Allow saving an incomplete local draft offline when saving as draft
      if (!autoConfirm) {
        saveKiryanaDraft({
          id: `kq-${Date.now()}`,
          shopName: shopName.trim(),
          cityId,
          neighborhood: neighborhood.trim(),
          quotationDate,
          expiryDate,
          entryMode: 'manual',
          shareAnonymizedConsent: shareConsent,
          rows: rows.map((r) => ({
            id: r.id,
            productName: r.productName,
            brand: r.brand,
            quantity: Number(r.quantity) || 1,
            unit: (r.unit as 'kg') || 'kg',
            quotedPricePkr: Number(r.quotedPricePkr) || 0,
            notes: r.notes,
          })),
          updatedAt: new Date().toISOString(),
        });
        setError(null);
        setNotice(`Saved local draft for "${shopName.trim()}".`);
      }
      return;
    }

    setError(null);
    setBusy(true);
    try {
      const created = await api.createQuotation({
        shop_label: shopName.trim(),
        city_id: cityId,
        neighborhood: neighborhood.trim() || null,
        quotation_date: quotationDate,
        validity_end: expiryDate || null,
        source_type: entryMode,
        sharing_consent_status: shareConsent ? 'opted_in_anonymized' : 'private',
        items,
      });

      if (autoConfirm) {
        await api.confirmQuotation(created.id);
        setNotice(
          `Confirmed private quotation for "${created.shop_label}" (Total PKR ${created.total_pkr}).`
        );
      } else {
        setNotice(
          `Saved quotation draft for "${created.shop_label}" (${created.review_status.replace('_', ' ')}).`
        );
      }
      await loadQuotations();
    } catch (err) {
      if (!autoConfirm) {
        saveKiryanaDraft({
          id: `kq-${Date.now()}`,
          shopName: shopName.trim(),
          cityId,
          neighborhood: neighborhood.trim(),
          quotationDate,
          expiryDate,
          entryMode: 'manual',
          shareAnonymizedConsent: shareConsent,
          rows: rows.map((r) => ({
            id: r.id,
            productName: r.productName,
            brand: r.brand,
            quantity: Number(r.quantity) || 1,
            unit: (r.unit as 'kg') || 'kg',
            quotedPricePkr: Number(r.quotedPricePkr) || 0,
            notes: r.notes,
          })),
          updatedAt: new Date().toISOString(),
        });
        setNotice(`Saved local draft for "${shopName.trim()}".`);
      } else {
        setError(err instanceof Error ? err.message : 'Could not save quotation.');
      }
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmExisting = async (id: string) => {
    setError(null);
    setBusy(true);
    try {
      const confirmed = await api.confirmQuotation(id);
      setNotice(`Confirmed quotation for "${confirmed.shop_label}".`);
      await loadQuotations();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not confirm quotation.');
    } finally {
      setBusy(false);
    }
  };

  const handleArchiveExisting = async (id: string) => {
    setError(null);
    setBusy(true);
    try {
      await api.archiveQuotation(id);
      setNotice('Quotation archived.');
      await loadQuotations();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not archive quotation.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteExisting = async (id: string) => {
    setError(null);
    setBusy(true);
    try {
      await api.deleteQuotation(id);
      setNotice('Private quotation deleted.');
      await loadQuotations();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete quotation.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.pages.kiryanaTitle}
        subtitle={t.pages.kiryanaSubtitle}
        actions={
          <DataSourceBadge
            sourceType={demoMode ? 'synthetic_demo' : 'user_reported_quotation'}
          />
        }
      />

      {/* SECTION B: Input Method */}
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {ENTRY_MODES.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setEntryMode(id)}
            aria-pressed={entryMode === id}
            className={`flex min-h-12 items-center gap-2.5 rounded-xl border p-3 text-left text-xs font-semibold transition-colors ${
              entryMode === id
                ? 'border-[#14532D] bg-[#DCFCE7]/50 text-[#14532D]'
                : 'border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {/* Pasted Quotation Text Parser */}
      {entryMode === 'whatsapp_quotation' && (
        <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#0F172A]">
              Paste Kiryana / WhatsApp Quotation Text
            </h2>
            <span className="text-[11px] text-[#64748B]">
              Deterministic parser · Never connects to your WhatsApp account
            </span>
          </div>
          <textarea
            aria-label="Pasted quotation text"
            rows={4}
            value={pastedText}
            onChange={(e) => setPastedText(e.target.value)}
            placeholder={
              'Cheeni 2 kg - Rs 340\nAata 10 kg - Rs 1250\nCooking oil 3 L - Rs 1650\nAnday 1 dozen - Rs 300'
            }
            className="w-full rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-sm"
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleParseText()}
            className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-60"
          >
            <FileText className="h-4 w-4" aria-hidden="true" />
            Parse Lines for Review
          </button>
        </section>
      )}

      {/* Gemini Multimodal Quotation Image Extraction (Phase 8) */}
      {(entryMode === 'shop_price_board' || entryMode === 'handwritten_quotation') && (
        <section className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
          <FileUpload
            id="kiryana-upload"
            label={`Upload ${entryMode.replace(/_/g, ' ')}`}
            description="JPEG, PNG, or WEBP (max 10 MB). Remove phone numbers or personal details before extracting. Always saved as private USER_REPORTED_QUOTATION after your review."
            onFileSelected={handleFile}
          />
          {stagedFileName && previewUrl && (
            <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/50 p-3.5">
              <div className="flex flex-wrap items-center gap-4">
                <img
                  src={previewUrl}
                  alt="Local quotation preview"
                  className="h-24 w-24 rounded-lg object-cover"
                />
                <div className="space-y-1 text-xs">
                  <p className="font-semibold text-[#0F172A]">{stagedFileName}</p>
                  <p className="text-[#92400E]">
                    Raw image is stripped of EXIF metadata and never persisted. Extracted items always require your confirmation and are never published automatically.
                  </p>
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
                <input
                  type="checkbox"
                  checked={aiImageConsent}
                  onChange={(e) => setAiImageConsent(e.target.checked)}
                />
                <span>
                  I consent to sending this quotation image to Google Gemini for one-time structured extraction.
                </span>
              </label>
              <button
                type="button"
                disabled={busy || !aiImageConsent}
                onClick={() => void handleExtractQuotationImage()}
                className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                {busy ? 'Extracting with Gemini...' : 'Extract Quotation with Gemini'}
              </button>
            </div>
          )}
        </section>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-medium text-[#DC2626]"
        >
          {error}
        </p>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-green-200 bg-[#DCFCE7] px-4 py-2.5 text-xs font-semibold text-[#14532D]"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {/* SECTION A & C–G: Shop Info + Quotation Item Editor */}
      <section className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-[#0F172A]">
            Private Local Shop Quotation
          </h2>
          <DataSourceBadge sourceType="user_reported_quotation" />
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <FormField id="kiryana-shop" label="Shop name or label" required>
            <input
              id="kiryana-shop"
              type="text"
              value={shopName}
              onChange={(e) => setShopName(e.target.value)}
              placeholder="e.g. My Neighborhood Kiryana"
              className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            />
          </FormField>

          <FormField id="kiryana-city" label={t.common.city}>
            <select
              id="kiryana-city"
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
          </FormField>

          <FormField id="kiryana-area" label="Neighborhood (optional)">
            <input
              id="kiryana-area"
              type="text"
              value={neighborhood}
              onChange={(e) => setNeighborhood(e.target.value)}
              placeholder="e.g. Johar Town"
              className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm"
            />
          </FormField>

          <FormField id="kiryana-date" label="Quotation date">
            <DateInput
              id="kiryana-date"
              value={quotationDate}
              onChange={setQuotationDate}
            />
          </FormField>

          <FormField id="kiryana-expiry" label="Expiry (optional)">
            <DateInput id="kiryana-expiry" value={expiryDate} onChange={setExpiryDate} />
          </FormField>
        </div>

        <div className="flex items-center justify-between pt-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
            Quoted Products & Price Basis
          </h3>
          <button
            type="button"
            onClick={() => setRows((prev) => [...prev, emptyRow(prev.length + 1)])}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            Add item
          </button>
        </div>

        <div className="space-y-2.5">
          {rows.map((r) => (
            <div
              key={r.id}
              className={`space-y-2 rounded-xl border p-3 ${
                r.needsClarification || r.priceBasis === 'UNKNOWN'
                  ? 'border-amber-300 bg-amber-50/40'
                  : 'border-[#E2E8F0] bg-[#F8FAFC]'
              }`}
            >
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-6">
                <input
                  type="text"
                  aria-label="Product name"
                  value={r.productName}
                  onChange={(e) => updateRow(r.id, { productName: e.target.value })}
                  placeholder="Product (e.g. Sugar)"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                />
                <input
                  type="number"
                  aria-label="Quantity"
                  min="0.01"
                  step="any"
                  value={r.quantity}
                  onChange={(e) => updateRow(r.id, { quantity: e.target.value })}
                  placeholder="Qty"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                />
                <select
                  aria-label="Unit"
                  value={r.unit}
                  onChange={(e) => updateRow(r.id, { unit: e.target.value })}
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                >
                  <option value="kg">kg</option>
                  <option value="g">g</option>
                  <option value="L">L</option>
                  <option value="mL">mL</option>
                  <option value="dozen">dozen</option>
                  <option value="unit">unit</option>
                </select>
                <input
                  type="number"
                  aria-label="Quoted price PKR"
                  min="0"
                  step="any"
                  value={r.quotedPricePkr}
                  onChange={(e) => updateRow(r.id, { quotedPricePkr: e.target.value })}
                  placeholder="Price (PKR)"
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                />
                <select
                  aria-label="Price basis"
                  value={r.priceBasis}
                  onChange={(e) =>
                    updateRow(r.id, { priceBasis: e.target.value as PriceBasis })
                  }
                  className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
                >
                  <option value="TOTAL_FOR_QUANTITY">Total for Quantity</option>
                  <option value="PRICE_PER_UNIT">Price per Unit</option>
                  <option value="UNKNOWN">Unknown (Needs Clarification)</option>
                </select>
                <button
                  type="button"
                  onClick={() => setRows((prev) => prev.filter((x) => x.id !== r.id))}
                  aria-label="Remove item"
                  className="inline-flex min-h-10 items-center justify-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 text-xs font-medium text-[#DC2626] hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Remove
                </button>
              </div>
              {(r.needsClarification || r.priceBasis === 'UNKNOWN') && (
                <p className="flex items-center gap-1.5 text-[11px] font-medium text-[#B45309]">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {r.clarificationReason ??
                      'Needs clarification: select Total for Quantity or Price per Unit before confirming.'}
                  </span>
                </p>
              )}
            </div>
          ))}
        </div>

        {/* Optional Future Anonymized Sharing Consent (Default OFF) */}
        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <label className="flex items-start gap-2.5 text-xs text-[#0F172A]">
            <input
              type="checkbox"
              checked={shareConsent}
              onChange={(e) => setShareConsent(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[#14532D]"
            />
            <span>
              <strong>Optional future anonymized price sharing (Default: OFF):</strong>{' '}
              Record consent preference for possible future community price comparison
              (only product, city, and price would ever be shared; shop labels, notes, and
              personal info always remain private; revocable anytime).{' '}
              <em>Nothing is published or crowdsourced during Phase 5.</em>
            </span>
          </label>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSaveQuotation(false)}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[#14532D] bg-white px-4 py-2 text-sm font-medium text-[#14532D] hover:bg-[#DCFCE7]/40 disabled:opacity-60"
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            Save Local Quotation Draft
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSaveQuotation(true)}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534] disabled:opacity-60"
          >
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Save & Confirm Quotation
          </button>
        </div>
      </section>

      {/* SECTION H: Saved Private Quotations & History */}
      <section className="space-y-3">
        <h2 className="text-base font-semibold text-[#0F172A]">
          {demoMode ? 'Synthetic Demo Quotation' : 'Saved Private Quotations & History'}
        </h2>
        {demoMode ? (
          <div className="rounded-2xl border border-purple-200 bg-white p-4">
            <div className="flex items-center gap-2">
              <p className="text-sm font-semibold text-[#0F172A]">
                {DEMO_KIRYANA_QUOTATION.shopName}
              </p>
              <DataSourceBadge sourceType="synthetic_demo" />
            </div>
            <p className="mt-1 text-xs text-[#64748B]">
              {DEMO_KIRYANA_QUOTATION.rows.length} item(s) · Date:{' '}
              {DEMO_KIRYANA_QUOTATION.quotationDate}
            </p>
          </div>
        ) : savedQuotations.length === 0 && kiryanaDrafts.length === 0 ? (
          <EmptyState
            title="No private quotations saved yet"
            description="Add your local shop name and quoted items above, or paste a WhatsApp price list to calculate normalized unit prices privately."
          />
        ) : (
          <div className="space-y-3">
            {kiryanaDrafts.map((d) => (
              <div
                key={d.id}
                data-testid="saved-kiryana-draft"
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E2E8F0] bg-white p-4"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-[#0F172A]">{d.shopName}</p>
                    <DataSourceBadge sourceType="user_reported_quotation" />
                    <QuotationStatusBadge status="draft" />
                  </div>
                  <p className="mt-1 text-xs text-[#64748B]">
                    {d.rows.length} item(s) · Date: {d.quotationDate}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => deleteKiryanaDraft(d.id)}
                  className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-red-200 px-2.5 py-1 text-xs font-medium text-[#DC2626] hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Delete
                </button>
              </div>
            ))}
            {savedQuotations.map((q) => (
              <article
                key={q.id}
                data-testid="saved-kiryana-quotation"
                className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-[#0F172A]">
                        {q.shop_label}
                      </h3>
                      <DataSourceBadge sourceType="user_reported_quotation" />
                      <QuotationStatusBadge status={q.review_status} />
                    </div>
                    <p className="mt-1 text-xs text-[#64748B]">
                      Date: {q.quotation_date} · {q.validity_label} · Total: PKR{' '}
                      <strong>{q.total_pkr}</strong>
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {q.review_status !== 'confirmed' && q.review_status !== 'archived' && (
                      <button
                        type="button"
                        disabled={busy || q.needs_clarification_count > 0}
                        onClick={() => void handleConfirmExisting(q.id)}
                        className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-[#14532D] px-3 py-1 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Confirm
                      </button>
                    )}
                    {q.review_status !== 'archived' && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleArchiveExisting(q.id)}
                        className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#E2E8F0] px-2.5 py-1 text-xs font-medium text-[#475569] hover:bg-slate-50"
                      >
                        <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                        Archive
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleDeleteExisting(q.id)}
                      className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-red-200 px-2.5 py-1 text-xs font-medium text-[#DC2626] hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Delete
                    </button>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#E2E8F0] text-[#64748B]">
                        <th className="py-1.5 pe-2">Product</th>
                        <th className="py-1.5 pe-2">Qty</th>
                        <th className="py-1.5 pe-2">Quoted</th>
                        <th className="py-1.5 pe-2">Normalized</th>
                        <th className="py-1.5">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {q.items.map((it) => (
                        <tr key={it.id} className="border-b border-slate-100 last:border-0">
                          <td className="py-1.5 pe-2 font-medium text-[#0F172A]">
                            {it.original_product_name}
                            {it.canonical_product_name && (
                              <span className="ms-1 text-[11px] text-[#64748B]">
                                ({it.canonical_product_name})
                              </span>
                            )}
                          </td>
                          <td className="py-1.5 pe-2">
                            {it.quantity} {it.unit}
                          </td>
                          <td className="py-1.5 pe-2">
                            PKR {it.line_total_pkr}
                          </td>
                          <td className="py-1.5 pe-2 font-semibold text-[#14532D]">
                            {it.normalized_unit_price
                              ? `PKR ${Number(it.normalized_unit_price).toFixed(2)} / ${it.normalized_unit}`
                              : 'Clarification needed'}
                          </td>
                          <td className="py-1.5 text-[11px] text-[#64748B]">
                            {it.needs_clarification ? 'Needs clarification' : it.confirmation_status}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
