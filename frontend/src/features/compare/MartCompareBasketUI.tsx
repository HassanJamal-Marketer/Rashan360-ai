import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCopy,
  Download,
  ExternalLink,
  Info,
  ListChecks,
  Store,
} from 'lucide-react';
import { DataSourceBadge } from '../../components/shared/StatusComponents';
import type {
  BackendBasketComparisonResponse,
  BackendShoppingListOut,
  BackendStrategyResult,
} from '../../services/api';
import { LocationScopeBadge } from './RetailCards';

function formatMinor(minor: number | null | undefined): string {
  if (minor == null) return 'Unknown';
  return `PKR ${(minor / 100).toLocaleString('en-PK', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function BasketCoverageIndicator({
  coverage,
}: {
  coverage: BackendStrategyResult['coverage'];
}) {
  const isComplete = coverage.is_complete_basket;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
        isComplete
          ? 'border-green-200 bg-[#DCFCE7] text-[#14532D]'
          : 'border-amber-200 bg-amber-50 text-[#D97706]'
      }`}
    >
      {isComplete ? (
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
      ) : (
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
      )}
      {coverage.fulfilled_line_count}/{coverage.requested_line_count} items (
      {Number(coverage.line_coverage_percentage).toFixed(0)}%)
    </span>
  );
}

export function StrategyComparisonCard({
  title,
  subtitle,
  result,
  isRecommended,
  onGenerateList,
}: {
  title: string;
  subtitle: string;
  result: BackendStrategyResult;
  isRecommended: boolean;
  onGenerateList: (strategy: 'single_store' | 'multi_store' | 'balanced') => void;
}) {
  return (
    <article
      data-testid={`strategy-card-${result.strategy}`}
      className={`flex flex-col justify-between rounded-2xl border bg-white p-4 shadow-xs ${
        isRecommended ? 'border-[#14532D] ring-1 ring-[#14532D]/20' : 'border-[#E2E8F0]'
      }`}
    >
      <div className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-[#0F172A]">{title}</h3>
              {isRecommended && (
                <span className="rounded-full bg-[#14532D] px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  Recommended
                </span>
              )}
            </div>
            <p className="text-xs text-[#64748B]">{subtitle}</p>
          </div>
          <BasketCoverageIndicator coverage={result.coverage} />
        </div>

        {/* Totals */}
        <div className="grid grid-cols-2 gap-2 rounded-xl bg-[#F8FAFC] p-3 text-xs">
          <div>
            <p className="text-[11px] text-[#64748B]">Grocery Subtotal</p>
            <p className="font-semibold text-[#0F172A]">
              {formatMinor(result.product_subtotal_minor)}
            </p>
          </div>
          <div>
            <p className="text-[11px] text-[#64748B]">Additional Costs</p>
            <p className="font-semibold text-[#0F172A]">
              {result.additional_costs_minor != null
                ? formatMinor(result.additional_costs_minor)
                : 'Unknown'}
            </p>
          </div>
          <div className="col-span-2 border-t border-[#E2E8F0] pt-2">
            <div className="flex items-baseline justify-between">
              <span className="text-[11px] font-medium text-[#64748B]">
                Estimated Final Total ({result.store_count} store
                {result.store_count === 1 ? '' : 's'})
              </span>
              <span className="text-base font-bold text-[#14532D]">
                {result.estimated_total_minor != null
                  ? formatMinor(result.estimated_total_minor)
                  : 'Unknown (Subtotal Only)'}
              </span>
            </div>
          </div>
        </div>

        {/* Savings */}
        {result.savings_vs_baseline && (
          <div className="rounded-lg border border-green-200 bg-[#DCFCE7]/50 px-3 py-2 text-xs text-[#14532D]">
            {result.savings_vs_baseline.note}
          </div>
        )}

        {/* Deterministic Explanation */}
        <p className="text-xs text-[#475569]">{result.explanation}</p>

        {/* Warnings */}
        {result.warnings.length > 0 && (
          <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-[#92400E]">
            {result.warnings.map((w, idx) => (
              <li key={idx} className="flex items-start gap-1.5">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{w}</span>
              </li>
            ))}
          </ul>
        )}

        {/* Store Allocations & Package Calculation Details */}
        {result.stores.length > 0 && (
          <div className="space-y-2">
            {result.stores.map((st) => (
              <div
                key={st.store_key}
                className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs"
              >
                <div className="flex items-center justify-between gap-2 font-semibold text-[#0F172A]">
                  <span className="flex items-center gap-1.5">
                    <Store className="h-3.5 w-3.5 text-[#14532D]" aria-hidden="true" />
                    {st.store_name}
                  </span>
                  <span>{formatMinor(st.product_subtotal_minor)}</span>
                </div>
                <ul className="mt-2 space-y-1.5">
                  {st.allocations.map((a) => (
                    <li
                      key={`${a.observation_id}-${a.package_count}`}
                      className="flex flex-wrap items-center justify-between gap-1 border-t border-slate-200/70 pt-1.5 text-[11px]"
                    >
                      <div>
                        <span className="font-medium text-[#0F172A]">
                          {a.package_count} × {a.original_product_name}
                        </span>{' '}
                        <span className="text-[#64748B]">
                          ({a.package_quantity} {a.package_unit} · Obs {a.observation_date})
                        </span>
                        <div className="mt-0.5 flex flex-wrap gap-1">
                          <LocationScopeBadge scope={a.location_scope} />
                          {a.product_url && (
                            <a
                              href={a.product_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-0.5 text-[#14532D] hover:underline"
                            >
                              Source
                              <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                            </a>
                          )}
                        </div>
                      </div>
                      <span className="font-semibold text-[#0F172A]">
                        {formatMinor(a.total_cost_minor)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}

        {/* Missing Products */}
        {result.missing_products.length > 0 && (
          <div className="rounded-xl border border-red-200 bg-red-50/70 p-2.5 text-[11px] text-[#991B1B]">
            <p className="font-semibold">Missing / Unavailable Products:</p>
            <ul className="mt-1 list-disc ps-4">
              {result.missing_products.map((mp) => (
                <li key={mp.product_id}>
                  <strong>{mp.product_id}</strong> ({mp.required_quantity} {mp.required_unit}):{' '}
                  {mp.reason}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-[#E2E8F0] pt-3">
        <span className="text-[11px] text-[#64748B]">
          Solver: <strong>{result.solver_status}</strong>
        </span>
        {result.stores.length > 0 && (
          <button
            type="button"
            onClick={() => onGenerateList(result.strategy)}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[#14532D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#166534]"
          >
            <ListChecks className="h-3.5 w-3.5" aria-hidden="true" />
            Shopping List
          </button>
        )}
      </div>
    </article>
  );
}

export function PbsBenchmarkCard({
  refBasket,
}: {
  refBasket: NonNullable<BackendBasketComparisonResponse['pbs_reference_basket']>;
}) {
  return (
    <div className="rounded-2xl border border-blue-200 bg-blue-50/50 p-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-semibold text-blue-950">
          <Info className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
          <span>{refBasket.label}</span>
        </div>
        <DataSourceBadge sourceType="pbs_surveyed_avg" />
      </div>
      <p className="mt-1.5 text-blue-900">
        {refBasket.covered_line_count}/{refBasket.requested_line_count} requested items matched
        official PBS weekly survey averages:{' '}
        <strong>{formatMinor(refBasket.estimated_reference_total_minor)}</strong>.
      </p>
      <p className="mt-1 text-[11px] text-blue-800">{refBasket.disclaimer}</p>
    </div>
  );
}

export function ShoppingListPreview({
  list,
  onCopy,
  copied,
}: {
  list: BackendShoppingListOut;
  onCopy: () => void;
  copied: boolean;
}) {
  const handleDownloadCsv = () => {
    const rows = [
      ['Store', 'Product', 'Brand', 'Packages', 'Package Size', 'Est Cost PKR', 'Obs Date'],
      ...list.store_groups.flatMap((g) =>
        g.items.map((it) => [
          g.store_name,
          it.original_product_name,
          it.brand_name ?? '',
          String(it.package_count),
          `${it.package_quantity} ${it.package_unit}`,
          (it.total_cost_minor / 100).toFixed(2),
          it.observation_date,
        ])
      ),
    ];
    const csv = rows
      .map((r) => r.map((v) => `"${v.replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `rashan360-shopping-list-${list.strategy}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section
      data-testid="shopping-list-preview"
      className="space-y-3 rounded-2xl border border-[#14532D]/30 bg-white p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-bold text-[#0F172A]">
            Store-Grouped Shopping List ({list.strategy.replace('_', ' ')})
          </h3>
          <p className="text-xs text-[#64748B]">
            Estimated total: <strong>{formatMinor(list.estimated_total_minor)}</strong> · No
            automated orders placed.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={onCopy}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
          >
            <ClipboardCopy className="h-3.5 w-3.5" aria-hidden="true" />
            {copied ? 'Copied!' : 'Copy Text'}
          </button>
          <button
            type="button"
            onClick={handleDownloadCsv}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Download CSV
          </button>
        </div>
      </div>

      <pre className="max-h-72 overflow-auto rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 font-mono text-xs text-[#0F172A]">
        {list.copyable_text}
      </pre>
    </section>
  );
}
