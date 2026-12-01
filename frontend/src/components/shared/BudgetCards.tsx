import { Link } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Calendar,
  CheckCircle2,
  Clock,
  Sparkles,
} from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import type { AgentStatusKind } from '../../types/domain';
import {
  calculateBudgetSummary,
  calculateDailyAllowance,
  calculateDaysUntilReset,
  formatPKR,
} from '../../utils/finance';

export function BudgetProgress({
  percentUsed,
  isOverspent,
}: {
  percentUsed: number;
  isOverspent: boolean;
}) {
  const barColor = isOverspent
    ? 'bg-[#DC2626]'
    : percentUsed >= 85
      ? 'bg-[#D97706]'
      : 'bg-[#16A34A]';

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs text-[#64748B]">
        <span>Budget utilization</span>
        <span className="font-semibold tabular-nums text-[#0F172A]">
          {isOverspent ? 'Over budget' : `${percentUsed}% used`}
        </span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={Math.min(100, Math.max(0, percentUsed))}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Monthly grocery budget utilization"
        className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
      >
        <div
          className={`h-full rounded-full transition-all ${barColor}`}
          style={{ width: `${Math.min(100, Math.max(0, percentUsed))}%` }}
        />
      </div>
    </div>
  );
}

export function DailyAllowanceCard({
  remainingPkr,
  daysRemaining,
  warning,
}: {
  remainingPkr: number;
  daysRemaining: number;
  warning: string | null;
}) {
  const daily = calculateDailyAllowance(remainingPkr, daysRemaining);
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
      <div className="flex items-center gap-1.5 text-xs font-medium text-[#64748B]">
        <Calendar className="h-3.5 w-3.5 text-[#14532D]" aria-hidden="true" />
        <span>Estimated Daily Allowance</span>
      </div>
      <p
        data-testid="daily-allowance-value"
        className="mt-1 text-lg font-bold tabular-nums text-[#14532D]"
      >
        {daily !== null ? formatPKR(daily, { decimals: 2 }) : '—'}
      </p>
      <p className="mt-0.5 text-xs text-[#64748B]">
        {warning
          ? warning
          : daysRemaining > 0
            ? `Across ${daysRemaining} days until reset`
            : 'Set a future budget-reset date'}
      </p>
    </div>
  );
}

export function BudgetSummary({
  onSetupClick,
}: {
  onSetupClick?: () => void;
}) {
  const { effectivePrefs, demoMode, t } = useAppState();
  const hasBudget = effectivePrefs.monthlyBudgetPkr > 0;
  const calc = calculateBudgetSummary(
    effectivePrefs.monthlyBudgetPkr,
    effectivePrefs.confirmedSpentPkr
  );
  const resetInfo = calculateDaysUntilReset(effectivePrefs.budgetResetDate);

  if (!hasBudget && !demoMode) {
    return (
      <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5">
        <h2 className="text-base font-semibold text-[#0F172A]">
          {t.home.setupCtaTitle}
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">{t.home.setupCtaBody}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {onSetupClick && (
            <button
              type="button"
              onClick={onSetupClick}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[#14532D] px-4 py-2 text-sm font-medium text-white hover:bg-[#166534]"
            >
              {t.home.setupCtaButton}
            </button>
          )}
          <Link
            to="/rescue"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-medium text-[#0F172A] hover:bg-slate-50"
          >
            Open Rashan Rescue
          </Link>
        </div>
      </section>
    );
  }

  return (
    <section
      aria-label={t.home.budgetSummaryTitle}
      className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-[#0F172A]">
            {t.home.budgetSummaryTitle}
          </h2>
          <p className="text-xs text-[#64748B]">
            {effectivePrefs.householdSize} household members
            {demoMode ? ' · Synthetic Demo Fixture' : ' · Local preferences'}
          </p>
        </div>
        <Link
          to="/rescue"
          className="inline-flex min-h-10 items-center gap-1 rounded-lg bg-[#DCFCE7] px-3 py-1.5 text-xs font-semibold text-[#14532D] hover:bg-green-200/70"
        >
          Plan budget
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <p className="text-xs font-medium text-[#64748B]">
            {t.home.monthlyBudget}
          </p>
          <p
            data-testid="monthly-budget-value"
            className="mt-1 text-lg font-bold tabular-nums text-[#0F172A]"
          >
            {formatPKR(calc.totalBudgetPkr)}
          </p>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <p className="text-xs font-medium text-[#64748B]">
            {t.home.confirmedSpending}
          </p>
          <p
            data-testid="confirmed-spent-value"
            className="mt-1 text-lg font-bold tabular-nums text-[#0F172A]"
          >
            {formatPKR(calc.spentPkr)}
          </p>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
          <p className="text-xs font-medium text-[#64748B]">
            {t.home.remainingBudget}
          </p>
          <p
            data-testid="remaining-budget-value"
            className={`mt-1 text-lg font-bold tabular-nums ${
              calc.isOverspent ? 'text-[#DC2626]' : 'text-[#14532D]'
            }`}
          >
            {formatPKR(calc.remainingPkr)}
          </p>
          <p className="mt-0.5 text-xs text-[#64748B]">
            {t.home.daysUntilReset}:{' '}
            <span className="font-semibold tabular-nums text-[#0F172A]">
              {resetInfo.hasDate ? resetInfo.daysRemaining : '—'}
            </span>
          </p>
        </div>

        <DailyAllowanceCard
          remainingPkr={calc.remainingPkr}
          daysRemaining={resetInfo.daysRemaining}
          warning={resetInfo.warning}
        />
      </div>

      <BudgetProgress
        percentUsed={calc.percentUsed}
        isOverspent={calc.isOverspent}
      />
    </section>
  );
}

const AGENT_STATUS_META: Record<
  AgentStatusKind,
  { title: string; badge: string; tone: string; icon: LucideIcon; body: string }
> = {
  no_active_plan: {
    title: 'No active adaptive grocery plan',
    badge: 'Not configured',
    tone: 'bg-slate-100 text-[#475569]',
    icon: Clock,
    body: 'Create a Rashan Rescue draft now; adaptive Gemini + Google ADK replanning activates in Phases 9–10.',
  },
  plan_awaiting_review: {
    title: 'Grocery plan awaiting your review',
    badge: 'Review required',
    tone: 'bg-blue-50 text-[#1D4ED8]',
    icon: Bot,
    body: 'Proposed whole-package quantities are ready for your explicit approval before saving.',
  },
  price_change_detected: {
    title: 'Price change detected (Demo Simulation)',
    badge: 'Action needed',
    tone: 'bg-amber-50 text-[#92400E]',
    icon: AlertTriangle,
    body: 'Synthetic demo fixture shows a cooking oil price change affecting your remaining PKR 6,500 budget.',
  },
  budget_shortfall_detected: {
    title: 'Budget shortfall detected',
    badge: 'Shortfall',
    tone: 'bg-red-50 text-[#DC2626]',
    icon: AlertTriangle,
    body: 'Remaining budget is below estimated essential basket cost. Review proposed substitutions.',
  },
  updated_plan_proposed: {
    title: 'Updated plan proposed (Demo Simulation)',
    badge: 'Approval needed',
    tone: 'bg-purple-50 text-purple-800',
    icon: Sparkles,
    body: 'Simulated replanning found a local kiryana substitution to keep the basket within PKR 6,500.',
  },
  plan_up_to_date: {
    title: 'Approved grocery plan is up to date',
    badge: 'On track',
    tone: 'bg-[#DCFCE7] text-[#14532D]',
    icon: CheckCircle2,
    body: 'No price or budget changes detected since last check.',
  },
};

export function AgentStatusCard({ status }: { status: AgentStatusKind }) {
  const meta = AGENT_STATUS_META[status];
  const Icon = meta.icon;

  return (
    <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#14532D]">
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold text-[#0F172A] sm:text-base">
                {meta.title}
              </h2>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${meta.tone}`}
              >
                {meta.badge}
              </span>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-[#64748B] sm:text-sm">
              {meta.body}
            </p>
          </div>
        </div>
        <Link
          to="/assistant"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#14532D] hover:bg-[#DCFCE7]/40"
        >
          Open Assistant
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>
    </section>
  );
}

export function ModuleCard({
  to,
  title,
  description,
  badge,
  icon: Icon,
}: {
  to: string;
  title: string;
  description: string;
  badge: string;
  icon: LucideIcon;
}) {
  return (
    <Link
      to={to}
      className="group flex flex-col justify-between rounded-2xl border border-[#E2E8F0] bg-white p-4 transition-colors hover:border-[#16A34A]"
    >
      <div>
        <div className="flex items-center justify-between gap-2">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#14532D]">
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
          <span className="rounded-full bg-[#F8FAFC] px-2.5 py-0.5 text-[11px] font-medium text-[#475569] ring-1 ring-[#E2E8F0]">
            {badge}
          </span>
        </div>
        <h3 className="mt-3 text-sm font-semibold text-[#0F172A] group-hover:text-[#14532D]">
          {title}
        </h3>
        <p className="mt-1 text-xs leading-relaxed text-[#64748B]">
          {description}
        </p>
      </div>
      <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#14532D]">
        Open module
        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
      </span>
    </Link>
  );
}
