import { AlertTriangle, CheckCircle2, Store } from 'lucide-react';
import { AccessibleModal } from '../../components/ui/AccessibleModal';
import { formatPKR } from '../../utils/finance';

export function ShoppingPlanSummary({
  estimatedTotalPkr,
  availableBudgetPkr,
  daysCovered,
  isDemo = false,
}: {
  estimatedTotalPkr: number | null;
  availableBudgetPkr: number;
  daysCovered: number;
  isDemo?: boolean;
}) {
  return (
    <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-[#0F172A]">
          Shopping Plan Summary {isDemo ? '(Synthetic Demo)' : ''}
        </h3>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-[#64748B]">
          {daysCovered} days horizon
        </span>
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <p className="text-xs text-[#64748B]">Available Budget</p>
          <p className="mt-0.5 text-base font-bold tabular-nums text-[#14532D]">
            {formatPKR(availableBudgetPkr)}
          </p>
        </div>
        <div className="rounded-xl bg-[#F8FAFC] p-3">
          <p className="text-xs text-[#64748B]">Optimized Basket Cost</p>
          <p className="mt-0.5 text-base font-bold tabular-nums text-[#0F172A]">
            {estimatedTotalPkr !== null ? formatPKR(estimatedTotalPkr) : 'Pending Phase 7 solver'}
          </p>
        </div>
      </div>
    </div>
  );
}

export function GroceryPlanTable({
  items,
}: {
  items: {
    name: string;
    packageSpec: string;
    quantity: number;
    estimatedCostPkr: number | null;
    storeName: string;
  }[];
}) {
  if (items.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-4 text-xs text-[#64748B]">
        Optimized whole-package allocations will appear here once the Phase 7 solver is integrated.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-white">
      <table className="w-full text-left text-xs sm:text-sm">
        <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
          <tr>
            <th className="px-3 py-2.5 font-medium">Item</th>
            <th className="px-3 py-2.5 font-medium">Package</th>
            <th className="px-3 py-2.5 font-medium">Qty</th>
            <th className="px-3 py-2.5 font-medium">Store</th>
            <th className="px-3 py-2.5 text-right font-medium">Est. Cost</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#E2E8F0]">
          {items.map((item) => (
            <tr key={`${item.name}-${item.storeName}`}>
              <td className="px-3 py-2.5 font-medium text-[#0F172A]">{item.name}</td>
              <td className="px-3 py-2.5 text-[#64748B]">{item.packageSpec}</td>
              <td className="px-3 py-2.5 tabular-nums">{item.quantity}</td>
              <td className="px-3 py-2.5 text-[#64748B]">{item.storeName}</td>
              <td className="px-3 py-2.5 text-right font-semibold tabular-nums">
                {item.estimatedCostPkr !== null ? formatPKR(item.estimatedCostPkr) : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function StoreAllocationCard({
  storeName,
  itemCount,
  subtotalPkr,
}: {
  storeName: string;
  itemCount: number;
  subtotalPkr: number | null;
}) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3.5">
      <div className="flex items-center gap-2.5">
        <Store className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
        <div>
          <p className="text-sm font-semibold text-[#0F172A]">{storeName}</p>
          <p className="text-xs text-[#64748B]">{itemCount} items allocated</p>
        </div>
      </div>
      <p className="text-sm font-bold tabular-nums text-[#14532D]">
        {subtotalPkr !== null ? formatPKR(subtotalPkr) : 'Pending'}
      </p>
    </div>
  );
}

export function BudgetShortfallAlert({
  shortfallPkr,
}: {
  shortfallPkr: number;
}) {
  return (
    <div
      role="alert"
      className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-[#DC2626]"
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div>
        <p className="font-semibold">
          Budget shortfall of {formatPKR(shortfallPkr)} detected
        </p>
        <p className="mt-0.5 text-red-700">
          Review optional items or approve a lower-cost brand/package substitution.
        </p>
      </div>
    </div>
  );
}

export function ProposedSubstitutionCard({
  originalItem,
  proposedItem,
  savingsPkr,
}: {
  originalItem: string;
  proposedItem: string;
  savingsPkr: number;
}) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-[#0F172A]">
          {originalItem} → {proposedItem}
        </span>
        <span className="rounded-full bg-[#DCFCE7] px-2 py-0.5 font-semibold tabular-nums text-[#14532D]">
          Save {formatPKR(savingsPkr)}
        </span>
      </div>
    </div>
  );
}

export function PlanApprovalDialog({
  open,
  onClose,
  onConfirm,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <AccessibleModal
      open={open}
      onClose={onClose}
      title="Approve Household Grocery Plan"
      description="Saving or replacing an approved plan always requires your explicit confirmation."
      maxWidthClass="max-w-md"
    >
      <div className="space-y-4">
        <div className="flex items-start gap-2.5 rounded-xl bg-[#DCFCE7]/60 p-3.5 text-xs text-[#14532D]">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            No purchases are placed automatically. Approval only saves your target plan.
          </span>
        </div>
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="min-h-11 rounded-lg border border-[#E2E8F0] px-4 py-2 text-sm font-medium text-[#0F172A]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="min-h-11 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white"
          >
            Approve Plan
          </button>
        </div>
      </div>
    </AccessibleModal>
  );
}
