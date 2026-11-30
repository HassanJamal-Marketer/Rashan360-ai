import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  Scale,
  Tag,
  Trash2,
} from 'lucide-react';
import {
  MEASUREMENT_UNITS,
  type EvidenceFileMeta,
  type ManualReceiptRow,
  type MeasurementUnit,
} from '../../types/domain';
import {
  formatPKR,
  type ReceiptArithmeticPreview,
} from '../../utils/finance';

export function EvidencePreview({
  files,
  onRemove,
}: {
  files: EvidenceFileMeta[];
  onRemove: (id: string) => void;
}) {
  if (files.length === 0) return null;

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {files.map((file) => (
        <div
          key={file.id}
          className="flex items-center gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3"
        >
          {file.previewUrl ? (
            <img
              src={file.previewUrl}
              alt={`Uploaded ${file.kind} evidence: ${file.fileName}`}
              className="h-12 w-12 shrink-0 rounded-lg object-cover ring-1 ring-[#E2E8F0]"
            />
          ) : (
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-[#F8FAFC] text-[#14532D] ring-1 ring-[#E2E8F0]">
              <FileText className="h-5 w-5" aria-hidden="true" />
            </div>
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-[#0F172A]">
              {file.fileName}
            </p>
            <p className="text-[11px] capitalize text-[#64748B]">
              {file.kind} · {(file.sizeBytes / 1024).toFixed(1)} KB
            </p>
          </div>
          <button
            type="button"
            onClick={() => onRemove(file.id)}
            aria-label={`Remove ${file.fileName}`}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[#DC2626] hover:bg-red-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ))}
    </div>
  );
}

export function ReceiptItemTable({
  rows,
  onChangeRow,
  onRemoveRow,
}: {
  rows: ManualReceiptRow[];
  onChangeRow: (id: string, patch: Partial<ManualReceiptRow>) => void;
  onRemoveRow: (id: string) => void;
}) {
  return (
    <div className="space-y-2.5">
      {rows.map((row) => (
        <div
          key={row.id}
          className="grid gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:grid-cols-12"
        >
          <div className="sm:col-span-3">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Product
            </label>
            <input
              type="text"
              aria-label="Receipt product name"
              value={row.productName}
              placeholder="Item name"
              onChange={(e) =>
                onChangeRow(row.id, { productName: e.target.value })
              }
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs sm:text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Qty & Unit
            </label>
            <div className="mt-0.5 flex gap-1">
              <input
                type="number"
                min={0}
                step="any"
                aria-label="Receipt quantity"
                value={row.quantity}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    quantity: Math.max(0, Number(e.target.value)),
                  })
                }
                className="min-h-10 w-16 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs tabular-nums"
              />
              <select
                aria-label="Receipt unit"
                value={row.unit}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    unit: e.target.value as MeasurementUnit,
                  })
                }
                className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-1.5 text-xs"
              >
                {MEASUREMENT_UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="sm:col-span-2">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Unit Price (PKR)
            </label>
            <input
              type="number"
              min={0}
              step="any"
              aria-label="Unit price PKR"
              value={row.unitPricePkr}
              onChange={(e) =>
                onChangeRow(row.id, {
                  unitPricePkr: Math.max(0, Number(e.target.value)),
                })
              }
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs tabular-nums"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Line Total (PKR)
            </label>
            <input
              type="number"
              min={0}
              step="any"
              aria-label="Line total PKR"
              value={row.lineTotalPkr}
              onChange={(e) =>
                onChangeRow(row.id, {
                  lineTotalPkr: Math.max(0, Number(e.target.value)),
                })
              }
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs tabular-nums"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Discount / Tax
            </label>
            <div className="mt-0.5 flex gap-1">
              <input
                type="number"
                min={0}
                step="any"
                aria-label="Row discount PKR"
                placeholder="Disc"
                value={row.discountPkr}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    discountPkr: Math.max(0, Number(e.target.value)),
                  })
                }
                className="min-h-10 w-1/2 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs tabular-nums"
              />
              <input
                type="number"
                min={0}
                step="any"
                aria-label="Row tax PKR"
                placeholder="Tax"
                value={row.taxPkr}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    taxPkr: Math.max(0, Number(e.target.value)),
                  })
                }
                className="min-h-10 w-1/2 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs tabular-nums"
              />
            </div>
          </div>
          <div className="flex items-end justify-end sm:col-span-1">
            <button
              type="button"
              onClick={() => onRemoveRow(row.id)}
              aria-label={`Remove receipt row ${row.productName || 'item'}`}
              className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-[#DC2626] hover:bg-red-50"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}

export function ArithmeticCheckCard({
  audit,
  confirmedDuplicates,
  onToggleDuplicateConfirm,
}: {
  audit: ReceiptArithmeticPreview;
  confirmedDuplicates: Record<string, boolean>;
  onToggleDuplicateConfirm: (name: string) => void;
}) {
  const lineIssues = audit.rowAudits.filter((r) => r.hasLineMismatch);
  const hasAnyIssue = lineIssues.length > 0 || audit.hasGrandTotalMismatch;

  return (
    <div className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {hasAnyIssue ? (
            <AlertTriangle className="h-5 w-5 text-[#D97706]" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="h-5 w-5 text-[#16A34A]" aria-hidden="true" />
          )}
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Layer 1: Billing Accuracy (Deterministic Arithmetic Preview)
          </h3>
        </div>
        <span
          data-testid="layer1-status"
          className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
            hasAnyIssue
              ? 'bg-amber-50 text-[#D97706]'
              : 'bg-[#DCFCE7] text-[#14532D]'
          }`}
        >
          {hasAnyIssue ? 'Discrepancy Detected' : 'Arithmetic Matches'}
        </span>
      </div>

      <dl className="grid gap-2.5 text-xs sm:grid-cols-4">
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <dt className="text-[#64748B]">Computed Subtotal</dt>
          <dd
            data-testid="computed-subtotal"
            className="mt-0.5 text-sm font-bold tabular-nums text-[#0F172A]"
          >
            {formatPKR(audit.computedSubtotalPkr, { decimals: 2 })}
          </dd>
        </div>
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <dt className="text-[#64748B]">Discounts / Tax</dt>
          <dd className="mt-0.5 text-sm font-semibold tabular-nums text-[#0F172A]">
            -{formatPKR(audit.totalDiscountPkr)} / +{formatPKR(audit.totalTaxPkr)}
          </dd>
        </div>
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <dt className="text-[#64748B]">Computed Grand Total</dt>
          <dd
            data-testid="computed-grand-total"
            className="mt-0.5 text-sm font-bold tabular-nums text-[#14532D]"
          >
            {formatPKR(audit.computedGrandTotalPkr, { decimals: 2 })}
          </dd>
        </div>
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <dt className="text-[#64748B]">Difference vs. Receipt</dt>
          <dd
            data-testid="grand-total-diff"
            className={`mt-0.5 text-sm font-bold tabular-nums ${
              audit.hasGrandTotalMismatch ? 'text-[#DC2626]' : 'text-[#16A34A]'
            }`}
          >
            {audit.grandTotalDiscrepancyPkr >= 0 ? '+' : ''}
            {formatPKR(audit.grandTotalDiscrepancyPkr, { decimals: 2 })}
          </dd>
        </div>
      </dl>

      {lineIssues.length > 0 && (
        <ul className="space-y-1.5 rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-950">
          {lineIssues.map((issue) => (
            <li key={issue.rowId}>
              <strong>{issue.productName}:</strong> Expected{' '}
              <span className="tabular-nums">
                {formatPKR(issue.expectedLineTotalPkr, { decimals: 2 })}
              </span>
              , receipt shows{' '}
              <span className="tabular-nums">
                {formatPKR(issue.enteredLineTotalPkr, { decimals: 2 })}
              </span>{' '}
              (diff{' '}
              <span className="font-semibold tabular-nums">
                {issue.lineDiscrepancyPkr >= 0 ? '+' : ''}
                {formatPKR(issue.lineDiscrepancyPkr, { decimals: 2 })}
              </span>
              ).
            </li>
          ))}
        </ul>
      )}

      {audit.repeatedProductNames.length > 0 && (
        <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-3 text-xs text-blue-950">
          <p className="font-semibold">
            Repeated item detected — User confirmation required
          </p>
          <p className="mt-0.5 text-blue-800">
            A repeated item is not treated as a duplicate charge unless you confirm you did not purchase the extra quantity.
          </p>
          <div className="mt-2 space-y-1.5">
            {audit.repeatedProductNames.map((name) => (
              <label key={name} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={Boolean(confirmedDuplicates[name])}
                  onChange={() => onToggleDuplicateConfirm(name)}
                  className="h-4 w-4 accent-[#14532D]"
                />
                <span>
                  I confirm &ldquo;{name}&rdquo; appears to be an unintended duplicate charge
                </span>
              </label>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function ShelfPriceComparison({
  shelfFileCount,
  demoItems,
}: {
  shelfFileCount: number;
  demoItems: {
    id: string;
    productName: string;
    shelfPricePkr: number;
    receiptPricePkr: number;
    promoNote: string;
  }[];
}) {
  return (
    <div className="space-y-3 rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Tag className="h-5 w-5 text-[#2563EB]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Layer 2: Shelf vs. Checkout Verification
          </h3>
        </div>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#64748B]">
          {demoItems.length > 0
            ? 'Demo Fixture Preview'
            : shelfFileCount > 0
              ? `${shelfFileCount} shelf photo(s) staged · Extraction Phase 8`
              : 'No shelf photo attached'}
        </span>
      </div>
      {demoItems.length > 0 ? (
        <ul className="space-y-2 text-xs">
          {demoItems.map((item) => (
            <li
              key={item.id}
              className="rounded-xl border border-purple-200 bg-purple-50/50 p-3"
            >
              <p className="font-semibold text-[#0F172A]">
                {item.productName} (DEMO DATA)
              </p>
              <p className="mt-0.5 text-[#64748B]">
                Shelf tag: {formatPKR(item.shelfPricePkr)} vs. Receipt:{' '}
                {formatPKR(item.receiptPricePkr)} · {item.promoNote}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-[#64748B]">
          Automated shelf-tag OCR and promotion condition matching arrive in Phase 8. Attached photos stay local in memory only.
        </p>
      )}
    </div>
  );
}

export function OfficialPriceComparison() {
  return (
    <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Scale className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Layer 3: Official Price Compliance
          </h3>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-[#D97706]">
          <Clock className="h-3 w-3" aria-hidden="true" />
          Pending Official Data (Phase 4)
        </span>
      </div>
      <p className="text-xs leading-relaxed text-[#64748B]">
        Official notified maximum price checks (Directorate of Industries Punjab) and PBS surveyed market price comparisons will activate once verified official feeds are ingested in Phase 4. Rashan360 never treats a PBS surveyed average as a legal maximum or claims a legal violation without verified evidence.
      </p>
    </div>
  );
}

export function AuditSummary({
  storeName,
  receiptDate,
  audit,
}: {
  storeName: string;
  receiptDate: string;
  audit: ReceiptArithmeticPreview;
}) {
  return (
    <div className="rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs">
      <h3 className="text-sm font-semibold text-[#0F172A]">
        Evidence-Backed Audit Summary
      </h3>
      <p className="mt-1 text-[#64748B]">
        Store: <strong>{storeName || 'Not specified'}</strong> · Date:{' '}
        <strong>{receiptDate || 'Not specified'}</strong> · Computed total:{' '}
        <strong className="tabular-nums">
          {formatPKR(audit.computedGrandTotalPkr, { decimals: 2 })}
        </strong>
      </p>
    </div>
  );
}

export function ComplaintDraftPreview({
  storeName,
  receiptDate,
  audit,
}: {
  storeName: string;
  receiptDate: string;
  audit: ReceiptArithmeticPreview;
}) {
  const hasDiscrepancy =
    audit.hasGrandTotalMismatch ||
    audit.rowAudits.some((r) => r.hasLineMismatch);

  return (
    <div className="space-y-2 rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <h3 className="text-sm font-semibold text-[#0F172A]">
        Neutral Consumer Inquiry Draft (Preview Only)
      </h3>
      <p className="text-xs text-[#64748B]">
        Rashan360 never submits complaints automatically and never accuses a retailer without verified evidence.
      </p>
      <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 font-mono text-xs leading-relaxed text-[#0F172A]">
        {hasDiscrepancy
          ? `Subject: Request for Billing Verification — ${storeName || '[Store Name]'} (${receiptDate || '[Date]'})\n\nDear Store Manager,\nUpon reviewing my receipt, the line items sum to ${formatPKR(audit.computedGrandTotalPkr, { decimals: 2 })} after discounts/tax, whereas the printed grand total shows ${formatPKR(audit.declaredGrandTotalPkr, { decimals: 2 })}. Kindly verify this billing discrepancy.`
          : 'No arithmetic discrepancy detected in Layer 1. No inquiry draft needed.'}
      </div>
    </div>
  );
}
