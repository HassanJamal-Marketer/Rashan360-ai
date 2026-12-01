import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppStateProvider } from '../src/context/AppStateContext';
import { AdaptiveReviewPanel } from '../src/features/adaptive/AdaptiveReviewPanel';

const MOCK_REVISION = {
  id: 'rev-101',
  original_plan_id: 'plan-1',
  original_plan_version_id: 'ver-1',
  proposed_plan_version_id: 'ver-2',
  triggering_event_ids: ['ev-1'],
  household_state_hash: 'hash-abc',
  plan_evaluation_status: 'BUDGET_SHORTFALL',
  revision_status: 'PROPOSED',
  impact_analysis: {
    plan_evaluation_status: 'BUDGET_SHORTFALL',
    available_planning_pkr: '4500.00',
    protected_reserve_pkr: '500.00',
    remaining_shortfall_pkr: '0.00',
  },
  plan_diff: [
    {
      canonical_product_id: 'cooking_oil',
      change_type: 'STORE_CHANGED',
      previous_store: 'Synthetic Store A',
      proposed_store: 'Synthetic Store B',
      previous_cost_minor: 165000,
      previous_cost_pkr: '1650.00',
      proposed_cost_minor: 172500,
      proposed_cost_pkr: '1725.00',
      financial_impact_minor: 7500,
      financial_impact_pkr: '75.00',
      reason: 'Eligible store changed (Synthetic Store A → Synthetic Store B).',
      requires_approval: true,
    },
  ],
  financial_comparison: {
    original_approved_total_minor: 548000,
    original_approved_total_pkr: '5480.00',
    original_remaining_cost_minor: 548000,
    original_remaining_cost_pkr: '5480.00',
    updated_original_remaining_cost_minor: 548000,
    updated_original_remaining_cost_pkr: '5480.00',
    revised_remaining_cost_minor: 450000,
    revised_remaining_cost_pkr: '4500.00',
    actual_remaining_budget_minor: 500000,
    actual_remaining_budget_pkr: '5000.00',
    protected_reserve_minor: 50000,
    protected_reserve_pkr: '500.00',
    available_planning_minor: 450000,
    available_planning_pkr: '4500.00',
    projected_remaining_budget_minor: 50000,
    projected_remaining_budget_pkr: '500.00',
    projected_unallocated_minor: 0,
    projected_unallocated_pkr: '0.00',
    original_updated_shortfall_minor: 98000,
    original_updated_shortfall_pkr: '980.00',
    remaining_shortfall_minor: 0,
    remaining_shortfall_pkr: '0.00',
    estimated_savings_minor: 0,
    estimated_savings_pkr: '0.00',
    note: 'Approving a plan never deducts actual spending.',
  },
  revised_plan: {},
  explanation_text: 'Your remaining budget dropped by PKR 1500.00, creating a PKR 980.00 shortfall.',
  explanation_source: 'deterministic_template',
  pending_action_id: null,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
  resolved_at: null,
};

const MOCK_NOTIF = {
  id: 'notif-1',
  notification_type: 'PLAN_REVISION_PROPOSED',
  severity: 'action_required',
  title: 'Budget shock detected — plan review recommended',
  message: 'Remaining budget fell to PKR 5000.00. Review proposed revision.',
  status: 'unread',
  related_plan_revision_id: 'rev-101',
  related_event_id: 'ev-1',
  created_at: '2026-12-01T10:00:00Z',
};

describe('Phase 10 AdaptiveReviewPanel', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders impact summary, plan diff, notifications, and executes explicit approval', async () => {
    const user = userEvent.setup();
    let approved = false;
    let dismissed = false;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = init?.method || 'GET';

      if (url.includes('/api/v1/adaptive/status')) {
        return new Response(
          JSON.stringify({
            processing_mode: 'durable_sqlite_outbox_post_commit',
            scheduled_background_monitoring: false,
            pending_event_count: 0,
            open_revision_count: approved ? 0 : 1,
            unread_notification_count: dismissed || approved ? 0 : 1,
            latest_revision: approved ? null : MOCK_REVISION,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.endsWith('/api/v1/notifications') && method === 'GET') {
        return new Response(
          JSON.stringify(dismissed || approved ? [] : [MOCK_NOTIF]),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/adaptive/revisions/rev-101/prepare-approval') && method === 'POST') {
        return new Response(
          JSON.stringify({
            action_id: 'act-55',
            revision_id: 'rev-101',
            action_type: 'APPROVE_PLAN_REVISION',
            title: 'Approve Revised Shopping Plan',
            summary: 'Approving does NOT deduct actual spending.',
            status: 'pending',
            expires_at: '2026-12-01T10:15:00Z',
            requires_explicit_user_confirmation: true,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/assistant/actions/act-55/confirm') && method === 'POST') {
        approved = true;
        return new Response(
          JSON.stringify({ id: 'act-55', status: 'confirmed' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/notifications/notif-1/dismiss') && method === 'POST') {
        dismissed = true;
        return new Response(
          JSON.stringify({ ...MOCK_NOTIF, status: 'dismissed' }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      return new Response(JSON.stringify({}), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    render(
      <MemoryRouter>
        <AppStateProvider>
          <AdaptiveReviewPanel />
        </AppStateProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/BUDGET_SHORTFALL/i)).toBeInTheDocument();
    });

    expect(screen.getAllByText(/PKR 5000\.00/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/PKR 4500\.00/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/STORE_CHANGED/i)).toBeInTheDocument();
    expect(screen.getByText(/Budget shock detected/i)).toBeInTheDocument();

    const approveBtn = screen.getByRole('button', { name: /Approve Revised Plan/i });
    await user.click(approveBtn);

    await waitFor(() => {
      expect(screen.getByText(/Revised shopping plan approved/i)).toBeInTheDocument();
    });
  });

  it('renders compact banner mode on HomePage with link to /rescue', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('/api/v1/adaptive/status')) {
        return new Response(
          JSON.stringify({
            processing_mode: 'durable_sqlite_outbox_post_commit',
            scheduled_background_monitoring: false,
            pending_event_count: 0,
            open_revision_count: 1,
            unread_notification_count: 1,
            latest_revision: MOCK_REVISION,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(JSON.stringify([MOCK_NOTIF]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    render(
      <MemoryRouter>
        <AppStateProvider>
          <AdaptiveReviewPanel compact />
        </AppStateProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Your grocery plan needs review/i)).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: /Review Revised Plan/i })).toHaveAttribute('href', '/rescue');
  });
});
