import { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ListChecks,
  Receipt,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type {
  BackendRescuePlanResponse,
  BackendShoppingListOut,
} from '../../services/api';
import { ShoppingListPreview } from '../compare/MartCompareBasketUI';

export function RescueOptimizationPanel({
  plan,
  shoppingList,
  busy,
  onApprove,
  onCancel,
  onGenerateList,
  onRecordPurchase,
}: {
  plan: BackendRescuePlanResponse;
  shoppingList: BackendShoppingListOut | null;
  busy: boolean;
  onApprove: () => void;
  onCancel: () => void;
  onGenerateList: () => void;
  onRecordPurchase: (amountPkr: number) => void;
}) {
  const [actualPurchasePkr, setActualPurchasePkr] = useState(
    plan.cash_flow.proposed_shopping_cost_pkr ?? ''
  );
  const [copied, setCopied] = useState(false);

  const isApproved = plan.approval_status === 'approved';
  const isCancelled = plan.plan_status === 'cancelled';

  return (
    <section
      data-testid="rescue-optimization-result"
      className="space-y-4 rounded-2xl border border-[#14532D]/25 bg-white p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-[#0F172A]">
              Rashan Rescue Plan v{plan.version_number}
            </h3>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                plan.affordability_status === 'AFFORDABLE'
                  ? 'border-green-200 bg-[#DCFCE7] text-[#14532D]'
                  : plan.affordability_status === 'UNAFFORDABLE'
                    ? 'border-red-200 bg-red-50 text-[#DC2626]'
                    : 'border-amber-200 bg-amber-50 text-[#D97706]'
              }`}
            >
              {plan.affordability_status}
            </span>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#475569]">
              {plan.completeness_status.replace(/_/g, ' ')}
            </span>
            <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-900">
              {plan.approval_status}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#475569]">{plan.explanation}</p>
        </div>
        <div className="text-right text-xs">
          <p className="text-[#64748B]">Essential Coverage</p>
          <p className="text-base font-bold text-[#14532D]">
            {Number(plan.essential_coverage_pct).toFixed(0)}%
          </p>
        </div>
      </div>

      {/* Projected Cash Flow */}
      <div className="grid gap-2.5 rounded-xl bg-[#F8FAFC] p-3.5 text-xs sm:grid-cols-3 lg:grid-cols-6">
        <div>
          <p className="text-[11px] text-[#64748B]">Actual Remaining</p>
          <p className="font-bold text-[#0F172A]">
            PKR {plan.cash_flow.actual_remaining_budget_pkr}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[#64748B]">Protected Reserve</p>
          <p className="font-bold text-[#14532D]">
            PKR {plan.cash_flow.protected_reserve_pkr}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[#64748B]">Available Planning</p>
          <p className="font-bold text-[#0F172A]">
            PKR {plan.cash_flow.available_planning_budget_pkr}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[#64748B]">Proposed Cost</p>
          <p className="font-bold text-[#2563EB]">
            {plan.cash_flow.proposed_shopping_cost_pkr
              ? `PKR ${plan.cash_flow.proposed_shopping_cost_pkr}`
              : 'Unknown'}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[#64748B]">Projected Remaining</p>
          <p className="font-bold text-[#0F172A]">
            {plan.cash_flow.projected_remaining_budget_pkr
              ? `PKR ${plan.cash_flow.projected_remaining_budget_pkr}`
              : 'Unknown'}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[#64748B]">Unallocated Balance</p>
          <p className="font-bold text-[#14532D]">
            {plan.cash_flow.projected_unallocated_balance_pkr
              ? `PKR ${plan.cash_flow.projected_unallocated_balance_pkr}`
              : 'Unknown'}
          </p>
        </div>
      </div>
      <p className="text-[11px] text-[#64748B]">{plan.cash_flow.note}</p>

      {/* Budget Shortfall / Data Gap Card */}
      {plan.shortfall.shortfall_type !== 'NONE' && (
        <div
          data-testid="budget-shortfall-card"
          className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950"
        >
          <div className="flex items-center gap-1.5 font-bold">
            <AlertTriangle className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
            <span>
              {plan.shortfall.shortfall_type.replace(/_/g, ' ')}
              {plan.shortfall.has_shortfall
                ? ` — Estimated Shortfall: PKR ${plan.shortfall.estimated_shortfall_pkr}`
                : ''}
            </span>
          </div>
          <p className="mt-1">{plan.shortfall.explanation}</p>
        </div>
      )}

      {/* Alternative Scenarios */}
      {plan.scenarios.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
            Calculated Alternative Scenarios
          </h4>
          <div className="grid gap-2.5 sm:grid-cols-2">
            {plan.scenarios.map((sc) => (
              <div
                key={sc.scenario_id}
                className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2 font-semibold text-[#0F172A]">
                  <span>{sc.title}</span>
                  <span>
                    {sc.estimated_total_pkr ? `PKR ${sc.estimated_total_pkr}` : 'Subtotal/Partial'}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[#475569]">{sc.description}</p>
                {sc.required_approvals.length > 0 && (
                  <p className="mt-1 text-[11px] font-medium text-[#D97706]">
                    Requires: {sc.required_approvals.join(', ')}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Explicit Human Approval + Shopping List Actions */}
      <div className="flex flex-wrap items-center gap-2.5 border-t border-[#E2E8F0] pt-3">
        {!isApproved && !isCancelled && (
          <button
            type="button"
            disabled={busy}
            onClick={onApprove}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#14532D] px-4 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-60"
          >
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            Approve Plan (Does Not Deduct Budget)
          </button>
        )}
        {isApproved && (
          <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#DCFCE7] px-3 py-2 text-xs font-semibold text-[#14532D]">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Approved Active Plan
          </span>
        )}
        <button
          type="button"
          disabled={busy}
          onClick={onGenerateList}
          className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
        >
          <ListChecks className="h-4 w-4" aria-hidden="true" />
          Generate Shopping List
        </button>
        {!isCancelled && (
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-2 text-xs font-medium text-[#DC2626] hover:bg-red-50"
          >
            <XCircle className="h-4 w-4" aria-hidden="true" />
            Cancel Plan
          </button>
        )}
      </div>

      {/* Record Confirmed Actual Purchase (deducts actual cost only) */}
      {isApproved && (
        <div className="flex flex-wrap items-end gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <label className="space-y-1 text-xs font-medium text-[#475569]">
            <span>Record Confirmed Actual Purchase (PKR)</span>
            <input
              type="number"
              min="0"
              step="any"
              value={actualPurchasePkr}
              onChange={(e) => setActualPurchasePkr(e.target.value)}
              placeholder="e.g. 5500"
              className="min-h-10 w-44 rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A]"
            />
          </label>
          <button
            type="button"
            disabled={busy || !Number(actualPurchasePkr)}
            onClick={() => onRecordPurchase(Number(actualPurchasePkr))}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#14532D] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
          >
            <Receipt className="h-4 w-4" aria-hidden="true" />
            Confirm Purchase
          </button>
        </div>
      )}

      {shoppingList && (
        <ShoppingListPreview
          list={shoppingList}
          copied={copied}
          onCopy={async () => {
            try {
              await navigator.clipboard.writeText(shoppingList.copyable_text);
              setCopied(true);
              setTimeout(() => setCopied(false), 3000);
            } catch {
              setCopied(false);
            }
          }}
        />
      )}
    </section>
  );
}
