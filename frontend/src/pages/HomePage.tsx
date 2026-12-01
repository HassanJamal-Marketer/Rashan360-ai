import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import {
  Bot,
  Building2,
  Info,
  ReceiptText,
  Scale,
  Send,
  Sparkles,
  Store,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import {
  AgentStatusCard,
  BudgetSummary,
  ModuleCard,
} from '../components/shared/BudgetCards';
import {
  BackendStatus,
  EmptyState,
  PageHeader,
} from '../components/shared/StatusComponents';
import { useAppState } from '../context/AppStateContext';
import { AdaptiveReviewPanel } from '../features/adaptive/AdaptiveReviewPanel';
import { SourceFreshnessIndicator } from '../features/compare/RetailCards';
import { HomeAnalyticsStrip } from '../features/pricepulse/HomeAnalyticsStrip';
import {
  api,
  type BackendPlannerStateOut,
  type BackendQuotationOut,
  type BackendRetailStatusOut,
} from '../services/api';
import { PROVISIONAL_CITIES } from '../types/domain';

export function HomePage() {
  const {
    effectivePrefs,
    userPrefs,
    demoMode,
    setOnboardingOpen,
    rescueDraft,
    kiryanaDrafts,
    language,
    t,
  } = useAppState();

  const [aiQuery, setAiQuery] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState<string | null>(null);
  const [retailStatus, setRetailStatus] = useState<BackendRetailStatusOut | null>(null);
  const [backendQuotations, setBackendQuotations] = useState<BackendQuotationOut[]>([]);
  const [plannerState, setPlannerState] = useState<BackendPlannerStateOut | null>(null);

  useEffect(() => {
    if (demoMode) return;
    let active = true;
    Promise.all([
      api.fetchRetailerStatus().catch(() => null),
      api.fetchQuotations().catch(() => [] as BackendQuotationOut[]),
      api.fetchPlannerState().catch(() => null),
    ]).then(([rs, qs, ps]) => {
      if (!active) return;
      setRetailStatus(rs);
      setBackendQuotations(qs);
      setPlannerState(ps);
    });
    return () => {
      active = false;
    };
  }, [demoMode]);

  const cityObj = PROVISIONAL_CITIES.find(
    (c) => c.id === effectivePrefs.cityId
  );
  const cityName = cityObj
    ? language === 'ur'
      ? cityObj.nameUr
      : cityObj.nameEn
    : effectivePrefs.cityId;

  const handleQuickAiSubmit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = aiQuery.trim();
    if (!trimmed) return;
    setSubmittedQuery(trimmed);
  };

  const recentItems: { id: string; title: string; meta: string; to: string }[] =
    [];
  if (rescueDraft && !demoMode) {
    recentItems.push({
      id: 'rescue-draft',
      title: `Rashan Rescue draft (${rescueDraft.requirements.length} items)`,
      meta: `Saved locally · Budget PKR ${rescueDraft.totalBudgetPkr.toLocaleString()}`,
      to: '/rescue',
    });
  }
  if (!demoMode) {
    backendQuotations.slice(0, 3).forEach((q) => {
      recentItems.push({
        id: `bq-${q.id}`,
        title: `Private quotation: ${q.shop_label}`,
        meta: `${q.review_status} · ${q.items.length} items · PKR ${q.total_pkr}`,
        to: '/kiryana',
      });
    });
    kiryanaDrafts.slice(0, 3).forEach((draft) => {
      recentItems.push({
        id: draft.id,
        title: `Local quotation: ${draft.shopName || 'Unnamed shop'}`,
        meta: `User-reported quotation · ${draft.rows.length} items`,
        to: '/kiryana',
      });
    });
  }
  if (demoMode) {
    recentItems.push(
      {
        id: 'demo-act-1',
        title: 'Synthetic Demo Receipt Audit — Sample Lahore Mart',
        meta: 'DEMO DATA · Arithmetic preview ready',
        to: '/haqcheck',
      },
      {
        id: 'demo-act-2',
        title: 'Synthetic Demo Quotation — Madina Kiryana',
        meta: 'DEMO DATA · 3 quoted staples',
        to: '/kiryana',
      }
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.home.greeting}
        subtitle={`${t.home.subtitle} (${t.common.city}: ${cityName})`}
        actions={
          !userPrefs.onboardingCompleted && !demoMode ? (
            <button
              type="button"
              onClick={() => setOnboardingOpen(true)}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {t.home.setupCtaButton}
            </button>
          ) : undefined
        }
      />

      {/* Section B: Household Budget Summary */}
      <BudgetSummary onSetupClick={() => setOnboardingOpen(true)} />

      {/* Section C: Adaptive Agent Status */}
      <AgentStatusCard
        status={
          demoMode
            ? 'updated_plan_proposed'
            : plannerState?.active_plan
              ? plannerState.pending_review_requests > 0
                ? 'plan_awaiting_review'
                : 'plan_up_to_date'
              : 'no_active_plan'
        }
      />

      {!demoMode && <AdaptiveReviewPanel compact />}

      {!demoMode && <HomeAnalyticsStrip />}

      {!demoMode && plannerState?.active_plan && (
        <section className="rounded-2xl border border-green-200 bg-[#DCFCE7]/40 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold text-[#14532D]">
              Active Rashan Rescue Plan · Essential Coverage:{' '}
              {Number(plannerState.active_plan.essential_coverage_pct).toFixed(0)}% ·
              Protected Reserve: PKR {plannerState.active_plan.budget_snapshot.protected_reserve_pkr}
            </p>
            <Link
              to="/rescue"
              className="font-semibold text-[#14532D] underline"
            >
              Open Plan
            </Link>
          </div>
          {plannerState.pending_review_requests > 0 && (
            <p className="mt-1 text-[#92400E]">
              {plannerState.pending_review_requests} pending plan review request(s) due to household updates.
            </p>
          )}
        </section>
      )}

      {/* Section E: Quick AI Input */}
      <section
        aria-label={t.home.quickAiTitle}
        className="rounded-2xl border border-[#E2E8F0] bg-white p-5"
      >
        <div className="flex items-center gap-2">
          <Bot className="h-5 w-5 text-[#14532D]" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-[#0F172A] sm:text-base">
            {t.home.quickAiTitle}
          </h2>
        </div>

        <form onSubmit={handleQuickAiSubmit} className="mt-3 flex flex-col gap-2 sm:flex-row">
          <label htmlFor="quick-ai-input" className="sr-only">
            {t.home.quickAiTitle}
          </label>
          <input
            id="quick-ai-input"
            type="text"
            value={aiQuery}
            onChange={(e) => setAiQuery(e.target.value)}
            placeholder={t.home.quickAiPlaceholder}
            className="min-h-11 flex-1 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 text-sm text-[#0F172A] placeholder:text-[#64748B] focus:border-[#16A34A] focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
            {t.home.quickAiSubmit}
          </button>
        </form>

        {submittedQuery && (
          <div
            role="status"
            className="mt-3 flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-[#BBF7D0] bg-[#DCFCE7]/50 p-3.5 text-xs text-[#14532D]"
          >
            <div className="flex items-start gap-2">
              <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p className="font-semibold">
                Google ADK Agent ready for: &ldquo;{submittedQuery}&rdquo;
              </p>
            </div>
            <Link
              to={`/assistant?q=${encodeURIComponent(submittedQuery)}`}
              className="inline-flex min-h-9 items-center rounded-lg bg-[#14532D] px-3 font-semibold text-white hover:bg-[#166534]"
            >
              Open in AI Assistant
            </Link>
          </div>
        )}
      </section>

      {/* Section D: Six Module Entry Points */}
      <section aria-label={t.home.modulesTitle} className="space-y-3">
        <h2 className="text-base font-semibold text-[#0F172A]">
          {t.home.modulesTitle}
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <ModuleCard
            to="/rescue"
            title={t.nav.rescue}
            description="Calculate daily allowance, deduct pantry stock, and prepare whole-package shopping requirements."
            badge="Budgeting"
            icon={Wallet}
          />
          <ModuleCard
            to="/haqcheck"
            title={t.nav.haqcheck}
            description="Three-layer receipt verification: deterministic math, shelf-tag checks, and official price limits."
            badge="Audit"
            icon={ReceiptText}
          />
          <ModuleCard
            to="/kiryana"
            title={t.nav.kiryana}
            description="Capture handwritten neighborhood shop rates and WhatsApp quotations with user-reported tags."
            badge="Local Shops"
            icon={Store}
          />
          <ModuleCard
            to="/compare"
            title={t.nav.compare}
            description="Compare single-store and multi-store baskets with travel and delivery fees included."
            badge="Comparison"
            icon={Scale}
          />
          <ModuleCard
            to="/prices"
            title={t.nav.prices}
            description="Official PBS & Punjab notified prices alongside personal consistent-basket inflation."
            badge="Intelligence"
            icon={TrendingUp}
          />
          <ModuleCard
            to="/assistant"
            title={t.nav.assistant}
            description="Gemini + Google ADK agentic workflow with transparent tool steps and human approval."
            badge="Adaptive AI"
            icon={Bot}
          />
        </div>
      </section>

      {/* Section F: Recent Activity */}
      <section
        aria-label={t.home.recentActivityTitle}
        className="space-y-3"
      >
        <h2 className="text-base font-semibold text-[#0F172A]">
          {t.home.recentActivityTitle}
        </h2>
        {recentItems.length === 0 ? (
          <EmptyState
            title="No household activity yet"
            description={t.home.recentActivityEmpty}
          />
        ) : (
          <ul className="divide-y divide-[#E2E8F0] rounded-2xl border border-[#E2E8F0] bg-white">
            {recentItems.map((item) => (
              <li key={item.id}>
                <Link
                  to={item.to}
                  className="flex min-h-14 items-center justify-between gap-3 px-4 py-3 hover:bg-[#F8FAFC]"
                >
                  <div>
                    <p className="text-sm font-medium text-[#0F172A]">
                      {item.title}
                    </p>
                    <p className="text-xs text-[#64748B]">{item.meta}</p>
                  </div>
                  <span className="text-xs font-semibold text-[#14532D]">
                    View
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Section G: Data Status */}
      <section aria-label={t.home.dataStatusTitle} className="space-y-3">
        <h2 className="text-base font-semibold text-[#0F172A]">
          {t.home.dataStatusTitle}
        </h2>
        {!demoMode && retailStatus && (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-[#0F172A]">
                <Building2 className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
                <span>Retailer & Local Kiryana Coverage</span>
              </div>
              <SourceFreshnessIndicator
                status={retailStatus.freshness_status}
                dateStr={retailStatus.latest_observation_date}
              />
            </div>
            <p className="mt-2 text-[#475569]">
              Connected live retailers: <strong>{retailStatus.connected_retailers}</strong> of{' '}
              {retailStatus.total_directory_retailers} audited · Verified stores/delivery hubs:{' '}
              <strong>{retailStatus.verified_stores}</strong> · Live retail prices:{' '}
              <strong>{retailStatus.total_retail_observations}</strong> (cities:{' '}
              {retailStatus.covered_cities.length > 0
                ? retailStatus.covered_cities.join(', ')
                : 'none yet — manual import available'}
              )
            </p>
            <p className="mt-1 text-[#64748B]">
              Selected city ({cityName}):{' '}
              {retailStatus.covered_cities.includes(effectivePrefs.cityId)
                ? 'Live retailer delivery observations available.'
                : 'No live retailer feed for this city yet — add private local shop rates in Kiryana Connect.'}
            </p>
          </div>
        )}
        <BackendStatus />
      </section>
    </div>
  );
}
