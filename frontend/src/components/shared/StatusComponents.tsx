import type { ReactNode } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Database,
  FlaskConical,
  Inbox,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import type { PriceSourceType } from '../../types/domain';

const SOURCE_LABELS: Record<
  PriceSourceType,
  { label: string; style: string }
> = {
  pbs_surveyed_min: { label: 'PBS Surveyed Min', style: 'bg-blue-50 text-[#2563EB] ring-blue-200' },
  pbs_surveyed_avg: { label: 'PBS Surveyed Avg', style: 'bg-blue-50 text-[#2563EB] ring-blue-200' },
  pbs_surveyed_max: { label: 'PBS Surveyed Max', style: 'bg-blue-50 text-[#2563EB] ring-blue-200' },
  official_notified_max: { label: 'Official Notified Max', style: 'bg-[#DCFCE7] text-[#14532D] ring-green-200' },
  retailer_advertised: { label: 'Retailer Advertised', style: 'bg-slate-100 text-[#0F172A] ring-slate-200' },
  user_reported_quotation: { label: 'User-reported quotation', style: 'bg-amber-50 text-[#92400E] ring-amber-200' },
  user_confirmed_receipt: { label: 'User-confirmed receipt', style: 'bg-[#DCFCE7] text-[#14532D] ring-green-200' },
  synthetic_demo: { label: 'DEMO DATA (Synthetic)', style: 'bg-purple-50 text-purple-800 ring-purple-200' },
};

export function DataSourceBadge({ sourceType }: { sourceType: PriceSourceType }) {
  const cfg = SOURCE_LABELS[sourceType];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1 ${cfg.style}`}
    >
      {sourceType === 'synthetic_demo' && (
        <FlaskConical className="h-3 w-3" aria-hidden="true" />
      )}
      {cfg.label}
    </span>
  );
}

export function FreshnessIndicator({
  dateLabel,
  status = 'unverified',
}: {
  dateLabel: string;
  status?: 'fresh' | 'stale' | 'unverified';
}) {
  const color =
    status === 'fresh'
      ? 'text-[#16A34A]'
      : status === 'stale'
        ? 'text-[#D97706]'
        : 'text-[#64748B]';
  return (
    <span className={`inline-flex items-center gap-1 text-xs ${color}`}>
      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
      <span>{dateLabel}</span>
    </span>
  );
}

export function DemoModeBanner() {
  const { demoMode, setDemoMode, backend, language, t } = useAppState();
  const isPublicBuildathon = Boolean(backend.version?.public_buildathon_demo);

  if (!demoMode && !isPublicBuildathon) return null;

  return (
    <>
      {isPublicBuildathon && (
        <div
          role="status"
          data-testid="buildathon-demo-notice"
          className="border-b border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-[#78350F]"
        >
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              <ShieldAlert className="h-4 w-4 shrink-0 text-[#92400E]" aria-hidden="true" />
              <span>
                {language === 'ur'
                  ? 'بلڈا تھون ڈیمو: صرف فرضی گھریلو معلومات استعمال کریں۔ سروس ری اسٹارٹ ہونے پر محفوظ ڈیٹا ری سیٹ ہو سکتا ہے۔'
                  : 'Buildathon demo: use fictional household information only. Saved information may reset when the service restarts.'}
              </span>
            </div>
            {!demoMode && (
              <button
                type="button"
                onClick={() => setDemoMode(true)}
                className="inline-flex min-h-9 items-center rounded-md border border-[#92400E] bg-white px-3 py-1 text-xs font-semibold text-[#78350F] hover:bg-amber-100"
              >
                {language === 'ur' ? 'نمونہ گھرانہ آزمائیں' : 'Try Sample Household'}
              </button>
            )}
          </div>
        </div>
      )}
      {demoMode && (
        <div
          role="status"
          data-testid="demo-mode-banner"
          className="border-b border-purple-200 bg-purple-50 px-4 py-2.5 text-xs text-purple-950"
        >
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-medium">
              <FlaskConical className="h-4 w-4 shrink-0 text-purple-700" aria-hidden="true" />
              <span>{t.common.demoActiveBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setDemoMode(false)}
              className="inline-flex min-h-9 items-center rounded-md border border-purple-300 bg-white px-2.5 py-1 text-xs font-semibold text-purple-900 hover:bg-purple-100"
            >
              {t.common.turnOffDemo}
            </button>
          </div>
        </div>
      )}
    </>
  );
}

export function BackendStatus({ compact = false }: { compact?: boolean }) {
  const { backend } = useAppState();

  if (backend.loading) {
    return (
      <div
        role="status"
        className="flex items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white p-3.5 text-sm text-[#64748B]"
      >
        <Loader2 className="h-4 w-4 animate-spin text-[#14532D]" aria-hidden="true" />
        <span>Checking backend API and SQLite connectivity...</span>
      </div>
    );
  }

  if (backend.error || !backend.health) {
    return (
      <div
        role="alert"
        data-testid="backend-error-banner"
        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-3.5 text-sm text-[#DC2626]"
      >
        <div className="flex items-start gap-2.5">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Backend unavailable</p>
            <p className="text-xs text-red-700">
              {backend.error || 'Could not reach /api/v1/health.'} Local drafts and calculations remain available.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void backend.refresh()}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-[#DC2626] hover:bg-red-50"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      </div>
    );
  }

  if (compact) {
    return (
      <div className="inline-flex items-center gap-2 rounded-full bg-[#DCFCE7] px-3 py-1 text-xs font-medium text-[#14532D]">
        <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" aria-hidden="true" />
        <span>API {backend.health.status.toUpperCase()}</span>
        <span aria-hidden="true">·</span>
        <span>DB {backend.health.database.status}</span>
      </div>
    );
  }

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <div className="rounded-xl border border-green-200 bg-[#DCFCE7]/40 p-3.5">
        <div className="flex items-center gap-1.5 text-xs font-medium text-[#14532D]">
          <CheckCircle2 className="h-4 w-4 text-[#16A34A]" aria-hidden="true" />
          Backend API
        </div>
        <p data-testid="health-status" className="mt-1 text-base font-semibold uppercase text-[#14532D]">
          {backend.health.status}
        </p>
        <p className="text-xs text-[#334155]">
          {backend.version ? `v${backend.version.version} (${backend.version.environment})` : backend.health.service}
        </p>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
        <div className="flex items-center gap-1.5 text-xs font-medium text-[#475569]">
          <Database className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
          Database
        </div>
        <p data-testid="db-status" className="mt-1 text-base font-semibold capitalize text-[#0F172A]">
          {backend.health.database.status}
        </p>
        <p className="text-xs text-[#475569]">Dialect: {backend.health.database.dialect}</p>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
        <div className="flex items-center gap-1.5 text-xs font-medium text-[#475569]">
          <ShieldAlert className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
          Official Price Feeds
        </div>
        {backend.dataStatus && backend.dataStatus.official_price_observations_count > 0 ? (
          <>
            <p className="mt-1 text-base font-semibold text-[#14532D]">
              PBS Active ({backend.dataStatus.official_price_observations_count.toLocaleString()} obs)
            </p>
            <p className="text-xs text-[#475569]">
              {backend.dataStatus.verified_pbs_cities_count} cities · {backend.dataStatus.mapped_commodities_count} commodities · Latest: {backend.dataStatus.latest_observation_date ?? '—'} ({backend.dataStatus.freshness_status})
            </p>
            <p className="mt-0.5 text-[11px] text-[#475569]">
              Notified limits: {backend.dataStatus.notified_rules_count > 0 ? `${backend.dataStatus.notified_rules_count} active` : 'Unavailable (no verified public feed)'}
            </p>
          </>
        ) : (
          <>
            <p className="mt-1 text-base font-semibold text-[#0F172A]">Pending Ingestion</p>
            <p className="text-xs text-[#475569]">Official PBS &amp; Lahore retailers not ingested yet</p>
          </>
        )}
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#E2E8F0] pb-4">
      <div className="min-w-0 space-y-1">
        <h1 className="text-xl font-bold tracking-tight text-[#0F172A] sm:text-2xl">
          {title}
        </h1>
        {subtitle && (
          <p className="max-w-2xl text-sm text-[#64748B]">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-8 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[#F8FAFC] text-[#64748B] ring-1 ring-[#E2E8F0]">
        <Inbox className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-[#0F172A]">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[#64748B]">
        {description}
      </p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = 'Something went wrong',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-[#DC2626]"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="text-xs text-red-700">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-[#DC2626] hover:bg-red-50"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}

export function LoadingSkeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading content" className="space-y-3">
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className="h-4 w-full animate-pulse rounded bg-slate-200"
          style={{ width: idx === lines - 1 ? '65%' : '100%' }}
        />
      ))}
    </div>
  );
}
