import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  ExternalLink,
  HelpCircle,
  MapPin,
  Store as StoreIcon,
  Tag,
  XCircle,
} from 'lucide-react';
import { DataSourceBadge } from '../../components/shared/StatusComponents';
import type {
  BackendRetailerOut,
  BackendRetailPriceOut,
  BackendStoreOut,
} from '../../services/api';

const SCOPE_LABELS: Record<string, { label: string; style: string; hint: string }> = {
  BRANCH_VERIFIED: {
    label: 'Branch Verified',
    style: 'border-emerald-200 bg-emerald-50 text-emerald-900',
    hint: 'Verified for this physical branch.',
  },
  CITY_VERIFIED: {
    label: 'City Verified',
    style: 'border-green-200 bg-[#DCFCE7] text-[#14532D]',
    hint: 'Scoped to this city.',
  },
  DELIVERY_AREA_VERIFIED: {
    label: 'Delivery Area Verified',
    style: 'border-blue-200 bg-blue-50 text-blue-900',
    hint: 'Verified online delivery price for this city.',
  },
  NATIONAL_ONLINE: {
    label: 'National Online Only',
    style: 'border-amber-200 bg-amber-50 text-amber-900',
    hint: 'Online advertised price. Local branch price and availability have not been verified.',
  },
  LOCATION_UNKNOWN: {
    label: 'Location Unknown',
    style: 'border-slate-300 bg-slate-100 text-slate-800',
    hint: 'Online advertised price. Local branch price and availability have not been verified.',
  },
};

export function LocationScopeBadge({ scope }: { scope: string }) {
  const cfg = SCOPE_LABELS[scope] ?? SCOPE_LABELS.LOCATION_UNKNOWN;
  return (
    <span
      title={cfg.hint}
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${cfg.style}`}
    >
      <MapPin className="h-3 w-3" aria-hidden="true" />
      {cfg.label}
    </span>
  );
}

export function AvailabilityIndicator({ status }: { status: string }) {
  if (status === 'available') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
        Available
      </span>
    );
  }
  if (status === 'unavailable') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-[#DC2626]">
        <XCircle className="h-3 w-3" aria-hidden="true" />
        Unavailable
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-[#475569]">
      <HelpCircle className="h-3 w-3" aria-hidden="true" />
      Stock Unknown
    </span>
  );
}

export function SourceFreshnessIndicator({
  status,
  dateStr,
}: {
  status: string;
  dateStr?: string | null;
}) {
  const isFresh = status === 'fresh' || status === 'recently_reported';
  const isStale = status === 'stale' || status === 'expired_quotation' || status === 'unavailable';
  const style = isFresh
    ? 'border-green-200 bg-[#DCFCE7] text-[#14532D]'
    : isStale
      ? 'border-red-200 bg-red-50 text-[#B91C1C]'
      : 'border-amber-200 bg-amber-50 text-[#92400E]';

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${style}`}
    >
      <Clock className="h-3 w-3" aria-hidden="true" />
      {status.replace(/_/g, ' ')}
      {dateStr ? ` · ${dateStr}` : ''}
    </span>
  );
}

export function QuotationStatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    confirmed: 'border-green-200 bg-[#DCFCE7] text-[#14532D]',
    draft: 'border-slate-200 bg-slate-100 text-slate-700',
    review_required: 'border-amber-200 bg-amber-50 text-[#92400E]',
    expired: 'border-red-200 bg-red-50 text-[#B91C1C]',
    archived: 'border-slate-200 bg-slate-50 text-slate-600',
  };
  const labels: Record<string, string> = {
    confirmed: 'Confirmed by you',
    draft: 'Draft',
    review_required: 'Needs clarification',
    expired: 'Expired quotation',
    archived: 'Archived',
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
        styles[status] ?? styles.draft
      }`}
    >
      {labels[status] ?? status}
    </span>
  );
}

export function RetailerCard({ retailer }: { retailer: BackendRetailerOut }) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Building2 className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-[#0F172A]">{retailer.name}</h3>
        </div>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-[#475569]">
          {retailer.verification_status.replace(/_/g, ' ')}
        </span>
      </div>
      <p className="mt-1.5 text-xs text-[#64748B]">
        Type: {retailer.retailer_type.replace(/_/g, ' ')} · Policy:{' '}
        {retailer.access_policy_status.replace(/_/g, ' ')}
      </p>
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium text-[#0F172A]">
          {retailer.store_count} store(s) · {retailer.observation_count} live price(s)
        </span>
        {retailer.website_url && (
          <a
            href={retailer.website_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-semibold text-[#14532D] hover:underline"
          >
            Source
            <ExternalLink className="h-3 w-3" aria-hidden="true" />
          </a>
        )}
      </div>
    </div>
  );
}

export function StoreCard({ store }: { store: BackendStoreOut }) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-[#0F172A]">
          <StoreIcon className="h-3.5 w-3.5 text-[#14532D]" aria-hidden="true" />
          <span>{store.branch_name}</span>
        </div>
        <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-[#475569]">
          {store.city_name} · {store.location_verification_status.replace(/_/g, ' ')}
        </span>
      </div>
      {store.delivery_coverage && (
        <p className="mt-1 text-[#475569]">{store.delivery_coverage}</p>
      )}
      <p className="mt-1 text-[#64748B]">
        Delivery fee:{' '}
        {store.delivery_fee_minor != null
          ? `PKR ${(store.delivery_fee_minor / 100).toFixed(0)}`
          : 'Unknown / checkout-dependent (never assumed PKR 0)'}
        {store.free_delivery_threshold_minor != null
          ? ` · Free delivery threshold: PKR ${(store.free_delivery_threshold_minor / 100).toFixed(0)}+`
          : ''}
      </p>
    </div>
  );
}

export function OfferConditionsCard({ item }: { item: BackendRetailPriceOut }) {
  if (!item.is_promotional && !item.offer_conditions) return null;
  return (
    <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50/70 p-2 text-[11px] text-amber-950">
      <div className="flex items-center gap-1 font-semibold">
        <Tag className="h-3 w-3" aria-hidden="true" />
        <span>
          {item.is_offer_expired
            ? 'Expired Offer'
            : item.is_offer_conditional
              ? 'Conditional Offer'
              : 'Promotional Offer'}
          {item.discount_percentage ? ` (${item.discount_percentage}% off)` : ''}
        </span>
      </div>
      <p className="mt-0.5">{item.eligibility_note}</p>
    </div>
  );
}

export function RetailPriceCard({ item }: { item: BackendRetailPriceOut }) {
  return (
    <article
      data-testid="retail-price-card"
      className="flex flex-col justify-between rounded-2xl border border-[#E2E8F0] bg-white p-4 shadow-xs"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-1.5">
          <DataSourceBadge sourceType="retailer_advertised" />
          <LocationScopeBadge scope={item.location_scope} />
        </div>

        <h3 className="mt-2.5 text-sm font-semibold text-[#0F172A]">
          {item.original_product_name}
        </h3>
        <p className="mt-0.5 text-xs text-[#64748B]">
          {item.retailer_name}
          {item.store_name ? ` · ${item.store_name}` : ''}
          {item.brand_name ? ` · Brand: ${item.brand_name}` : ''}
        </p>

        <div className="mt-3 flex items-baseline justify-between gap-2 rounded-xl bg-[#F8FAFC] p-3">
          <div>
            <p className="text-[11px] font-medium text-[#64748B]">
              Advertised ({item.original_package_quantity} {item.original_package_unit})
            </p>
            <p className="text-lg font-bold text-[#14532D]">
              {item.currency} {item.amount_pkr}
            </p>
            {item.regular_amount_pkr && (
              <p className="text-[11px] text-[#64748B] line-through">
                Regular: {item.currency} {item.regular_amount_pkr}
              </p>
            )}
          </div>
          <div className="text-right">
            <p className="text-[11px] font-medium text-[#64748B]">Normalized</p>
            <p className="text-sm font-semibold text-[#0F172A]">
              PKR {Number(item.normalized_unit_price).toFixed(2)} / {item.normalized_unit}
            </p>
          </div>
        </div>

        <OfferConditionsCard item={item} />

        {(item.location_scope === 'NATIONAL_ONLINE' ||
          item.location_scope === 'LOCATION_UNKNOWN') && (
          <p className="mt-2 flex items-start gap-1 text-[11px] text-[#D97706]">
            <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" aria-hidden="true" />
            <span>
              Online advertised price. Local branch price and availability have not been
              verified.
            </span>
          </p>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-2.5 text-[11px] text-[#64748B]">
        <div className="flex flex-wrap items-center gap-1.5">
          <AvailabilityIndicator status={item.availability_status} />
          <SourceFreshnessIndicator
            status={item.freshness_status}
            dateStr={item.observation_date}
          />
        </div>
        {item.product_url && (
          <a
            href={item.product_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-semibold text-[#14532D] hover:underline"
          >
            Source Page
            <ExternalLink className="h-3 w-3" aria-hidden="true" />
          </a>
        )}
      </div>
    </article>
  );
}
