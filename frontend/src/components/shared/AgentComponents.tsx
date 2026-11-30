import {
  AlertCircle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Loader2,
  ShieldCheck,
} from 'lucide-react';
import type {
  AgentActivityStep,
  AgentStepStatus,
  ProposedPlanChange,
} from '../../types/domain';
import { formatPKR } from '../../utils/finance';

const STEP_META: Record<
  AgentStepStatus,
  { label: string; style: string; icon: typeof Clock }
> = {
  pending: { label: 'Pending', style: 'bg-slate-100 text-[#64748B]', icon: Clock },
  running: { label: 'Running', style: 'bg-blue-50 text-[#2563EB]', icon: Loader2 },
  completed: { label: 'Completed', style: 'bg-[#DCFCE7] text-[#14532D]', icon: CheckCircle2 },
  failed: { label: 'Failed', style: 'bg-red-50 text-[#DC2626]', icon: AlertCircle },
  requires_approval: { label: 'Requires Approval', style: 'bg-amber-50 text-[#D97706]', icon: ShieldCheck },
};

export function AgentActivityTimeline({
  steps,
}: {
  steps: AgentActivityStep[];
}) {
  if (steps.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-4 text-xs text-[#64748B]">
        No real agent tool executions have run yet. Gemini + Google ADK tool calling will populate this timeline in Phase 9.
      </p>
    );
  }

  return (
    <ol className="space-y-3" aria-label="Agent activity timeline">
      {steps.map((step) => {
        const meta = STEP_META[step.status];
        const Icon = meta.icon;
        return (
          <li
            key={step.id}
            className="flex items-start gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3.5"
          >
            <span
              className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${meta.style}`}
            >
              <Icon
                className={`h-4 w-4 ${step.status === 'running' ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-[#0F172A]">{step.label}</p>
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${meta.style}`}
                >
                  {meta.label}
                </span>
              </div>
              <p className="mt-1 text-xs text-[#64748B]">{step.detail}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function HumanApprovalCard({
  title,
  summary,
  disabled = false,
  disabledReason,
  onApprove,
  onReject,
}: {
  title: string;
  summary: string;
  disabled?: boolean;
  disabledReason?: string;
  onApprove: () => void;
  onReject: () => void;
}) {
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4">
      <div className="flex items-start gap-2.5">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-[#D97706]" aria-hidden="true" />
        <div className="min-w-0 flex-1 space-y-2">
          <h3 className="text-sm font-semibold text-[#0F172A]">{title}</h3>
          <p className="text-xs leading-relaxed text-[#64748B]">{summary}</p>
          {disabled && disabledReason && (
            <p className="text-xs font-medium text-[#D97706]">{disabledReason}</p>
          )}
          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              disabled={disabled}
              onClick={onApprove}
              className="inline-flex min-h-11 items-center rounded-lg bg-[#14532D] px-4 py-2 text-xs font-semibold text-white hover:bg-[#166534] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Approve changes
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={onReject}
              className="inline-flex min-h-11 items-center rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-xs font-semibold text-[#0F172A] hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Keep current plan
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function ProposedPlanChangeCard({
  change,
}: {
  change: ProposedPlanChange;
}) {
  const isSaving = change.deltaPkr < 0;
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-[#0F172A]">{change.itemName}</p>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums ${
            isSaving
              ? 'bg-[#DCFCE7] text-[#14532D]'
              : 'bg-amber-50 text-[#D97706]'
          }`}
        >
          {isSaving ? '' : '+'}
          {formatPKR(change.deltaPkr)}
        </span>
      </div>
      <div className="mt-2 grid gap-1.5 text-xs text-[#64748B] sm:grid-cols-2">
        <p>
          <span className="font-medium text-[#0F172A]">Current:</span> {change.currentPlan}
        </p>
        <p>
          <span className="font-medium text-[#14532D]">Proposed:</span> {change.proposedChange}
        </p>
      </div>
      <p className="mt-1.5 text-xs text-[#64748B]">{change.reason}</p>
    </div>
  );
}

export function SourceReferenceList({
  sources,
}: {
  sources: { label: string; note: string }[];
}) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-[#64748B]">
        Source References
      </h4>
      <ul className="mt-2 space-y-1.5 text-xs text-[#0F172A]">
        {sources.map((src) => (
          <li key={src.label} className="flex items-start gap-1.5">
            <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#64748B]" aria-hidden="true" />
            <span>
              <strong>{src.label}:</strong>{' '}
              <span className="text-[#64748B]">{src.note}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
