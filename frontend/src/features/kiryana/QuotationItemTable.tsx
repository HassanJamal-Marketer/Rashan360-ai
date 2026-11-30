import { Trash2 } from 'lucide-react';
import {
  MEASUREMENT_UNITS,
  type KiryanaQuotationRow,
  type MeasurementUnit,
} from '../../types/domain';

export function QuotationItemTable({
  rows,
  disabled = false,
  onChangeRow,
  onRemoveRow,
}: {
  rows: KiryanaQuotationRow[];
  disabled?: boolean;
  onChangeRow: (id: string, patch: Partial<KiryanaQuotationRow>) => void;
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
              Product Name
            </label>
            <input
              type="text"
              disabled={disabled}
              aria-label="Quotation product name"
              placeholder="e.g. Chakki Atta / آٹا"
              value={row.productName}
              onChange={(e) =>
                onChangeRow(row.id, { productName: e.target.value })
              }
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs sm:text-sm"
            />
          </div>

          <div className="sm:col-span-2">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Brand / Grade
            </label>
            <input
              type="text"
              disabled={disabled}
              aria-label="Quotation brand"
              placeholder="Optional"
              value={row.brand}
              onChange={(e) => onChangeRow(row.id, { brand: e.target.value })}
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs"
            />
          </div>

          <div className="sm:col-span-3">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Quantity & Unit
            </label>
            <div className="mt-0.5 flex gap-1">
              <input
                type="number"
                min={0}
                step="any"
                disabled={disabled}
                aria-label="Quotation quantity"
                value={row.quantity}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    quantity: Math.max(0, Number(e.target.value)),
                  })
                }
                className="min-h-10 w-20 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs tabular-nums"
              />
              <select
                disabled={disabled}
                aria-label="Quotation unit"
                value={row.unit}
                onChange={(e) =>
                  onChangeRow(row.id, {
                    unit: e.target.value as MeasurementUnit,
                  })
                }
                className="min-h-10 rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs"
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
              Quoted Price (PKR)
            </label>
            <input
              type="number"
              min={0}
              step="any"
              disabled={disabled}
              aria-label="Quoted price PKR"
              value={row.quotedPricePkr}
              onChange={(e) =>
                onChangeRow(row.id, {
                  quotedPricePkr: Math.max(0, Number(e.target.value)),
                })
              }
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs tabular-nums"
            />
          </div>

          <div className="sm:col-span-1">
            <label className="block text-[11px] font-medium text-[#64748B]">
              Notes
            </label>
            <input
              type="text"
              disabled={disabled}
              aria-label="Quotation item notes"
              placeholder="..."
              value={row.notes}
              onChange={(e) => onChangeRow(row.id, { notes: e.target.value })}
              className="mt-0.5 min-h-10 w-full rounded-lg border border-[#E2E8F0] bg-white px-2 text-xs"
            />
          </div>

          <div className="flex items-end justify-end sm:col-span-1">
            {!disabled && (
              <button
                type="button"
                onClick={() => onRemoveRow(row.id)}
                aria-label={`Remove quotation row ${row.productName || 'item'}`}
                className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-[#DC2626] hover:bg-red-50"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
