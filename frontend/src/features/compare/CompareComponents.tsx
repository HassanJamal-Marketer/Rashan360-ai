import { DataSourceBadge, FreshnessIndicator } from '../../components/shared/StatusComponents';
import type { DemoBasketOption, DemoProductOffer } from '../../types/domain';
import { formatPKR } from '../../utils/finance';

export function ProductCard({ offer }: { offer: DemoProductOffer }) {
  return (
    <article className="rounded-2xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[#0F172A]">
            {offer.productName}
          </h3>
          <p className="text-xs text-[#64748B]">
            {offer.brand} · {offer.packageQuantity} {offer.unit} · {offer.retailerName}
          </p>
        </div>
        <DataSourceBadge sourceType={offer.sourceType} />
      </div>

      <div className="mt-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="text-lg font-bold tabular-nums text-[#14532D]">
            {formatPKR(offer.advertisedPricePkr)}
          </p>
          <p className="text-xs tabular-nums text-[#64748B]">
            {offer.normalizedUnitPriceLabel}
          </p>
        </div>
        <div className="text-right">
          <span className="inline-block rounded-full bg-[#F8FAFC] px-2.5 py-0.5 text-[11px] font-medium capitalize text-[#0F172A] ring-1 ring-[#E2E8F0]">
            {offer.availability.replace('_', ' ')}
          </span>
          <div className="mt-1">
            <FreshnessIndicator dateLabel={offer.observationDate} status="unverified" />
          </div>
        </div>
      </div>
      <p className="mt-2 border-t border-[#E2E8F0] pt-2 text-[11px] text-[#64748B]">
        Source: {offer.sourceLabel}
      </p>
    </article>
  );
}

export function PriceComparisonTable({
  baskets,
}: {
  baskets: DemoBasketOption[];
}) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-[#E2E8F0] bg-white">
      <table className="w-full text-left text-xs sm:text-sm">
        <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
          <tr>
            <th className="px-4 py-3 font-medium">Basket Option</th>
            <th className="px-3 py-3 font-medium">Stores</th>
            <th className="px-3 py-3 text-right font-medium">Subtotal</th>
            <th className="px-3 py-3 text-right font-medium">Delivery</th>
            <th className="px-3 py-3 text-right font-medium">Travel</th>
            <th className="px-3 py-3 text-right font-medium">Total Est.</th>
            <th className="px-3 py-3 font-medium">Coverage</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#E2E8F0]">
          {baskets.map((b) => (
            <tr key={b.id}>
              <td className="px-4 py-3">
                <p className="font-semibold text-[#0F172A]">{b.label}</p>
                <p className="text-xs text-[#64748B]">{b.notes}</p>
              </td>
              <td className="px-3 py-3 text-xs text-[#64748B]">
                {b.stores.length} ({b.stores.join(', ')})
              </td>
              <td className="px-3 py-3 text-right tabular-nums">
                {formatPKR(b.subtotalPkr)}
              </td>
              <td className="px-3 py-3 text-right tabular-nums">
                {b.deliveryChargePkr !== null ? formatPKR(b.deliveryChargePkr) : 'Unknown'}
              </td>
              <td className="px-3 py-3 text-right tabular-nums">
                {b.travelCostPkr !== null ? formatPKR(b.travelCostPkr) : 'Unknown'}
              </td>
              <td className="px-3 py-3 text-right font-bold tabular-nums text-[#14532D]">
                {b.totalEstimatedPkr !== null ? formatPKR(b.totalEstimatedPkr) : 'Incomplete'}
              </td>
              <td className="px-3 py-3 text-xs tabular-nums">
                {b.matchedItems} matched · {b.missingItems} missing
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
