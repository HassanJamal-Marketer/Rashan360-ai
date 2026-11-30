import { ExternalLink, Info } from 'lucide-react';
import type { LatestOfficialPrice } from '../../types/system';
import { AccessibleModal } from '../ui/AccessibleModal';
import { DataSourceBadge } from './StatusComponents';

export function GovernmentPriceDetail({
  record,
  onClose,
}: {
  record: LatestOfficialPrice | null;
  onClose: () => void;
}) {
  if (!record) return null;

  return (
    <AccessibleModal
      open={Boolean(record)}
      onClose={onClose}
      title={`${record.product_name} — ${record.city_name}`}
      description="Official Pakistan Bureau of Statistics (PBS) Weekly SPI observation"
      maxWidthClass="max-w-lg"
    >
      <div className="space-y-4 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <DataSourceBadge sourceType="pbs_surveyed_avg" />
          <span className="rounded-full bg-[#F8FAFC] px-2.5 py-0.5 font-medium text-[#0F172A] ring-1 ring-[#E2E8F0]">
            Freshness: {record.freshness_status}
          </span>
          <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 font-medium text-[#14532D]">
            {record.verification_status}
          </span>
        </div>

        <dl className="grid grid-cols-2 gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <div>
            <dt className="text-[#64748B]">Original Package</dt>
            <dd className="mt-0.5 font-semibold tabular-nums text-[#0F172A]">
              {record.original_package_quantity} {record.original_package_unit}
            </dd>
          </div>
          <div>
            <dt className="text-[#64748B]">Normalized Avg Unit Price</dt>
            <dd className="mt-0.5 font-semibold tabular-nums text-[#14532D]">
              {record.normalized_avg_unit_price
                ? `PKR ${Number(record.normalized_avg_unit_price).toFixed(2)} / ${record.normalized_unit}`
                : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[#64748B]">Surveyed Min / Avg / Max</dt>
            <dd className="mt-0.5 font-semibold tabular-nums text-[#0F172A]">
              {record.min_pkr ? `PKR ${record.min_pkr}` : '—'} /{' '}
              {record.avg_pkr ? `PKR ${record.avg_pkr}` : '—'} /{' '}
              {record.max_pkr ? `PKR ${record.max_pkr}` : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[#64748B]">Observation / Publication Date</dt>
            <dd className="mt-0.5 font-semibold tabular-nums text-[#0F172A]">
              {record.observation_date}
              {record.publication_date ? ` (pub ${record.publication_date})` : ''}
            </dd>
          </div>
        </dl>

        {record.source_reference && (
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-3">
            <p className="font-semibold text-[#0F172A]">Original PBS Description &amp; Row</p>
            <p className="mt-0.5 font-mono text-[11px] text-[#64748B]">
              {record.source_reference}
            </p>
          </div>
        )}

        {record.source_url && (
          <a
            href={record.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#14532D] hover:bg-[#DCFCE7]/40"
          >
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            Open Official PBS Source Document
          </a>
        )}

        <div className="flex items-start gap-2 rounded-xl border border-blue-200 bg-blue-50 p-3 text-blue-950">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2563EB]" aria-hidden="true" />
          <p>
            PBS market prices represent surveyed market prices and are not necessarily legally enforceable maximum retail prices.
          </p>
        </div>
      </div>
    </AccessibleModal>
  );
}
