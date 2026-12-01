import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  RefreshCw,
  ShieldAlert,
  X,
  XCircle,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { useAppState } from '../../context/AppStateContext';
import {
  ApiError,
  adaptiveApi,
  assistantApi,
  type BackendAdaptiveRevision,
  type BackendAdaptiveStatus,
  type BackendHouseholdNotification,
} from '../../services/api';

interface AdaptiveReviewPanelProps {
  compact?: boolean;
}

export function AdaptiveReviewPanel({ compact = false }: AdaptiveReviewPanelProps) {
  const { demoMode } = useAppState();
  const [statusData, setStatusData] = useState<BackendAdaptiveStatus | null>(null);
  const [notifications, setNotifications] = useState<BackendHouseholdNotification[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (demoMode) return;
    const controller = new AbortController();
    let active = true;
    Promise.all([
      adaptiveApi.getStatus(controller.signal).catch(() => null),
      adaptiveApi.listNotifications(controller.signal).catch(() => []),
    ]).then(([st, notifs]) => {
      if (!active) return;
      setStatusData(st);
      setNotifications(notifs);
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, [demoMode]);

  const refresh = async () => {
    try {
      const [st, notifs] = await Promise.all([
        adaptiveApi.getStatus(),
        adaptiveApi.listNotifications(),
      ]);
      setStatusData(st);
      setNotifications(notifs);
    } catch {
      // Offline fallback
    }
  };

  const handleEvaluateNow = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await adaptiveApi.evaluate();
      await refresh();
      setNotice(
        `Deterministic evaluation completed (${res.plan_evaluation_status}). Processed ${res.processed_events} pending event(s).`
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Adaptive evaluation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleApproveRevision = async (rev: BackendAdaptiveRevision) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const prepared = await adaptiveApi.prepareApproval(rev.id);
      await assistantApi.confirmAction(prepared.action_id, prepared.canonical_payload);
      await refresh();
      setNotice(
        'Revised shopping plan approved and activated. Previous plan superseded safely; actual budget unchanged.'
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Revision approval failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRejectRevision = async (rev: BackendAdaptiveRevision) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adaptiveApi.rejectRevision(rev.id);
      await refresh();
      setNotice('Proposed revision rejected. Your original approved shopping plan remains unchanged.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Revision rejection failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDismissNotif = async (id: string) => {
    try {
      await adaptiveApi.dismissNotification(id);
      await refresh();
    } catch {
      // Ignore
    }
  };

  if (demoMode) return null;

  const latestRev = statusData?.latest_revision ?? null;
  const unreadCount = statusData?.unread_notification_count ?? 0;

  // Compact HomePage banner: only renders when genuine pending review or unread notifications exist
  if (compact) {
    if (!latestRev && unreadCount === 0) return null;
    return (
      <section
        aria-label="Adaptive plan review status"
        data-testid="adaptive-review-banner"
        className="space-y-2.5 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
            <span>
              {latestRev
                ? `Your grocery plan needs review (${latestRev.plan_evaluation_status})`
                : `${unreadCount} unread household update(s)`}
            </span>
          </div>
          <Link
            to="/rescue"
            className="inline-flex min-h-9 items-center rounded-lg bg-[#14532D] px-3 font-semibold text-white"
          >
            Review Revised Plan
          </Link>
        </div>
        {latestRev && <p className="leading-relaxed">{latestRev.explanation_text}</p>}
      </section>
    );
  }

  // Full RescuePage adaptive panel
  return (
    <section
      aria-label="Adaptive plan review and notifications"
      data-testid="adaptive-review-panel"
      className="space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Adaptive Plan Review &amp; Household Notifications
          </h2>
          {unreadCount > 0 && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
              {unreadCount} unread
            </span>
          )}
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => void handleEvaluateNow()}
          className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-xs font-semibold text-[#0F172A] hover:bg-slate-100 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} aria-hidden="true" />
          Re-evaluate Active Plan
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-[#DC2626]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-xl border border-[#BBF7D0] bg-[#DCFCE7] px-3.5 py-2.5 text-xs font-medium text-[#14532D]"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{notice}</span>
        </div>
      )}

      {latestRev ? (
        <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/40 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#0F172A]">
              Pending Plan Revision — {latestRev.plan_evaluation_status}
            </span>
            <span className="rounded-full bg-white px-2.5 py-0.5 text-[10px] font-semibold text-[#64748B]">
              Source: {latestRev.explanation_source}
            </span>
          </div>

          <p className="text-[#334155]">{latestRev.explanation_text}</p>

          <div className="grid gap-2 sm:grid-cols-4">
            <div className="rounded-lg bg-white p-2.5">
              <p className="text-[#64748B]">Actual Remaining Budget</p>
              <p className="font-semibold text-[#0F172A]">
                PKR {latestRev.financial_comparison.actual_remaining_budget_pkr}
              </p>
            </div>
            <div className="rounded-lg bg-white p-2.5">
              <p className="text-[#64748B]">Available (After Reserve)</p>
              <p className="font-semibold text-[#0F172A]">
                PKR {latestRev.financial_comparison.available_planning_pkr}
              </p>
            </div>
            <div className="rounded-lg bg-white p-2.5">
              <p className="text-[#64748B]">Revised Remaining Cost</p>
              <p className="font-semibold text-[#14532D]">
                PKR {latestRev.financial_comparison.revised_remaining_cost_pkr ?? 'N/A'}
              </p>
            </div>
            <div className="rounded-lg bg-white p-2.5">
              <p className="text-[#64748B]">Remaining Shortfall</p>
              <p className="font-semibold text-[#DC2626]">
                PKR {latestRev.financial_comparison.remaining_shortfall_pkr}
              </p>
            </div>
          </div>

          {latestRev.plan_diff.length > 0 && (
            <div className="space-y-1.5">
              <p className="font-semibold text-[#0F172A]">Requirement-Level Plan Comparison</p>
              {latestRev.plan_diff.map((d, idx) => (
                <div
                  key={idx}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2"
                >
                  <span>
                    <strong className="text-[#0F172A]">{d.canonical_product_id}</strong> ({d.change_type}):{' '}
                    {d.reason}
                  </span>
                  {d.proposed_cost_pkr && (
                    <span className="font-semibold text-[#14532D]">PKR {d.proposed_cost_pkr}</span>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleApproveRevision(latestRev)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#14532D] px-4 text-xs font-semibold text-white disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Approve Revised Plan
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleRejectRevision(latestRev)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-semibold text-[#DC2626] disabled:opacity-50"
            >
              <XCircle className="h-3.5 w-3.5" />
              Reject &amp; Keep Original Plan
            </button>
          </div>
        </div>
      ) : (
        <p className="text-xs text-[#64748B]">
          No pending adaptive plan revisions. When confirmed budget, purchase, pantry, or eligible price changes impact your approved plan, a grounded proposal will appear here for your approval.
        </p>
      )}

      {notifications.length > 0 && (
        <div className="space-y-2 border-t border-[#E2E8F0] pt-3">
          <p className="text-xs font-semibold text-[#0F172A]">Recent Household Notifications</p>
          {notifications.slice(0, 5).map((n) => (
            <div
              key={n.id}
              className="flex items-start justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 text-xs"
            >
              <div>
                <p className="font-semibold text-[#0F172A]">{n.title}</p>
                <p className="text-[#475569]">{n.message}</p>
              </div>
              <button
                type="button"
                aria-label={`Dismiss notification ${n.title}`}
                onClick={() => void handleDismissNotif(n.id)}
                className="p-1 text-[#94A3B8] hover:text-[#0F172A]"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
