import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppStateProvider } from '../src/context/AppStateContext';
import { AssistantPage } from '../src/pages/AssistantPage';

describe('Phase 9 Google ADK AssistantPage', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders ADK status, sends a message, shows genuine tool trace, and confirms a pending action', async () => {
    const user = userEvent.setup();
    let confirmed = false;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString();
      const method = init?.method || 'GET';

      if (url.includes('/api/v1/assistant/status')) {
        return new Response(
          JSON.stringify({
            enabled: true,
            configured: true,
            available: true,
            adk_version: '2.15.1',
            agent_name: 'rashan360_agent',
            instruction_version: 'rashan360-adk-v1.0.0',
            model: 'gemini-3.5-flash-lite',
            max_tool_calls: 10,
            max_turns: 5,
            timeout_seconds: 60,
            deterministic_fallback_available: true,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.endsWith('/api/v1/assistant/conversations') && method === 'GET') {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }

      if (url.endsWith('/api/v1/assistant/conversations') && method === 'POST') {
        return new Response(
          JSON.stringify({
            id: 'conv-1',
            title: 'Plan my groceries',
            language: 'en',
            status: 'active',
            message_count: 0,
            created_at: '2026-12-01T00:00:00Z',
            updated_at: '2026-12-01T00:00:00Z',
          }),
          { status: 201, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/assistant/conversations/conv-1/messages') && method === 'POST') {
        return new Response(
          JSON.stringify({
            conversation_id: 'conv-1',
            user_message_id: 'm1',
            assistant_message: {
              id: 'm2',
              role: 'assistant',
              content: 'Essential basket costs PKR 5480.00 against PKR 6000.00 available.',
              structured_cards: [],
              source_references: [],
              model_used: 'gemini-3.5-flash-lite',
              latency_ms: 1200,
              usage: {},
              created_at: '2026-12-01T00:00:01Z',
            },
            tool_events: [
              {
                tool_name: 'optimize_grocery_basket',
                execution_id: 'ex-1',
                started_at: '2026-12-01T00:00:00Z',
                completed_at: '2026-12-01T00:00:01Z',
                duration_ms: 85,
                status: 'completed',
                safe_summary: 'Optimized grocery basket: affordability=AFFORDABLE.',
                source_references: [],
                error_code: null,
              },
            ],
            pending_actions: [],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/assistant/actions/act-1/confirm') && method === 'POST') {
        confirmed = true;
        return new Response(
          JSON.stringify({
            id: 'act-1',
            conversation_id: 'conv-1',
            action_type: 'APPROVE_SHOPPING_PLAN',
            title: 'Approve Shopping Plan v1',
            summary: 'Approve plan v1 (PKR 5480.00).',
            canonical_payload: { plan_id: 'p1', plan_version_id: 'v1' },
            plan_version_id: 'v1',
            status: 'confirmed',
            created_at: '2026-12-01T00:00:01Z',
            expires_at: '2026-12-01T00:15:01Z',
            resolved_at: '2026-12-01T00:01:00Z',
            execution_result: { plan_status: 'approved' },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      if (url.includes('/api/v1/assistant/conversations/conv-1') && method === 'GET') {
        return new Response(
          JSON.stringify({
            conversation: {
              id: 'conv-1',
              title: 'Plan my groceries',
              language: 'en',
              status: 'active',
              message_count: 2,
              created_at: '2026-12-01T00:00:00Z',
              updated_at: '2026-12-01T00:00:01Z',
            },
            messages: [
              {
                id: 'm1',
                role: 'user',
                content: 'Plan my groceries until payday.',
                structured_cards: [],
                source_references: [],
                model_used: null,
                latency_ms: null,
                usage: {},
                created_at: '2026-12-01T00:00:00Z',
              },
              {
                id: 'm2',
                role: 'assistant',
                content: 'Essential basket costs PKR 5480.00 against PKR 6000.00 available.',
                structured_cards: [],
                source_references: [
                  {
                    source_type: 'PBS_WEEKLY_SPI',
                    source_title: 'PBS Weekly SPI',
                    city: 'Lahore',
                    observation_date: '2026-11-26',
                  },
                ],
                model_used: 'gemini-3.5-flash-lite',
                latency_ms: 1200,
                usage: {},
                created_at: '2026-12-01T00:00:01Z',
              },
            ],
            tool_events: [
              {
                id: 'ev-1',
                tool_name: 'optimize_grocery_basket',
                execution_id: 'ex-1',
                started_at: '2026-12-01T00:00:00Z',
                completed_at: '2026-12-01T00:00:01Z',
                duration_ms: 85,
                status: 'completed',
                safe_summary: 'Optimized grocery basket: affordability=AFFORDABLE.',
                source_references: [],
                error_code: null,
              },
            ],
            pending_actions: [
              {
                id: 'act-1',
                conversation_id: 'conv-1',
                action_type: 'APPROVE_SHOPPING_PLAN',
                title: 'Approve Shopping Plan v1',
                summary: 'Approve plan v1 (PKR 5480.00).',
                canonical_payload: { plan_id: 'p1', plan_version_id: 'v1' },
                plan_version_id: 'v1',
                status: confirmed ? 'confirmed' : 'pending',
                created_at: '2026-12-01T00:00:01Z',
                expires_at: '2026-12-01T00:15:01Z',
                resolved_at: confirmed ? '2026-12-01T00:01:00Z' : null,
                execution_result: {},
              },
            ],
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }

      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(
      <MemoryRouter>
        <AppStateProvider>
          <AssistantPage />
        </AppStateProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/AVAILABLE • gemini-3.5-flash-lite/i)).toBeInTheDocument();
    });

    const input = screen.getByLabelText(/Enter your household grocery request/i);
    await user.type(input, 'Plan my groceries until payday.');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => {
      expect(screen.getByText(/Essential basket costs PKR 5480.00/i)).toBeInTheDocument();
      expect(screen.getByText('optimize_grocery_basket')).toBeInTheDocument();
      expect(screen.getByText('Approve Shopping Plan v1')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Confirm Action/i }));
    await waitFor(() => {
      expect(screen.getByText(/Confirmed and executed: Approve Shopping Plan v1/i)).toBeInTheDocument();
    });
  });
});
