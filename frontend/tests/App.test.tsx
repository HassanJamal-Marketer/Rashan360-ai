import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../src/App';
import { ErrorBoundary } from '../src/components/shared/ErrorBoundary';
import {
  AppStateProvider,
  STORAGE_KEYS,
} from '../src/context/AppStateContext';

function mockHealthyBackend() {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input);
    if (url.endsWith('/api/v1/health')) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            status: 'ok',
            service: 'Rashan360 AI',
            database: { status: 'connected', dialect: 'sqlite' },
            timestamp: '2026-11-30T08:00:00+00:00',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );
    }
    if (url.endsWith('/api/v1/version')) {
      return Promise.resolve(
        new Response(
          JSON.stringify({
            app_name: 'Rashan360 AI',
            version: '0.1.0',
            environment: 'development',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );
    }
    return Promise.resolve(new Response(null, { status: 404 }));
  });
}

function renderApp(initialRoute = '/') {
  return render(
    <ErrorBoundary>
      <AppStateProvider>
        <MemoryRouter initialEntries={[initialRoute]}>
          <AppRoutes />
        </MemoryRouter>
      </AppStateProvider>
    </ErrorBoundary>
  );
}

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.lang = 'en';
  document.documentElement.dir = 'ltr';
});

describe('Phase 2 Rashan360 AI Frontend Suite', () => {
  it('renders all eight application routes and navigates via desktop sidebar', async () => {
    mockHealthyBackend();
    const user = userEvent.setup();
    renderApp('/');

    expect(
      await screen.findByRole('heading', {
        name: /Household Affordability Overview/i,
      })
    ).toBeInTheDocument();

    const sidebar = screen.getByRole('navigation', {
      name: /Primary navigation/i,
    });

    const routes = [
      { link: 'Rashan Rescue', heading: /Rashan Rescue/i },
      { link: 'HaqCheck 2.0', heading: /HaqCheck 2\.0/i },
      { link: 'Kiryana Connect', heading: /Kiryana Connect/i },
      { link: 'MartCompare', heading: /MartCompare/i },
      { link: 'PricePulse', heading: /PricePulse/i },
      { link: 'Adaptive Agent', heading: /Adaptive AI Assistant/i },
      { link: 'Settings', heading: /Settings & Preferences/i },
      { link: 'Home', heading: /Household Affordability Overview/i },
    ];

    for (const r of routes) {
      await user.click(within(sidebar).getByRole('link', { name: r.link }));
      expect(
        await screen.findByRole('heading', { level: 1, name: r.heading }, { timeout: 6000 })
      ).toBeInTheDocument();
    }
  }, 15000);

  it('persists household preferences and recovers cleanly from corrupted localStorage', async () => {
    mockHealthyBackend();
    window.localStorage.setItem(STORAGE_KEYS.PREFS, '{corrupted-json');

    const user = userEvent.setup();
    renderApp('/settings');

    // Should recover without crashing and load defaults
    const budgetInput = await screen.findByLabelText(/Monthly grocery budget/i);
    await user.clear(budgetInput);
    await user.type(budgetInput, '30000');

    await user.click(
      screen.getByRole('button', { name: /Save Household Preferences/i })
    );

    const stored = JSON.parse(
      window.localStorage.getItem(STORAGE_KEYS.PREFS) || '{}'
    );
    expect(stored.monthlyBudgetPkr).toBe(30000);
  });

  it('supports adding/removing grocery rows and rejects negative quantities in Rashan Rescue', async () => {
    mockHealthyBackend();
    const user = userEvent.setup();
    renderApp('/rescue');

    await user.click(screen.getByRole('button', { name: /3\. Needs/i }));
    await user.click(screen.getByRole('button', { name: /Add grocery item/i }));

    const qtyInput = screen.getByLabelText(/Required grocery quantity/i);
    fireEvent.change(qtyInput, { target: { value: '-5' } });
    expect(
      await screen.findByText(/cannot be negative/i)
    ).toBeInTheDocument();

    const removeBtn = screen.getByRole('button', {
      name: /Remove requirement/i,
    });
    await user.click(removeBtn);
    expect(
      screen.getByText(/No grocery requirements added yet/i)
    ).toBeInTheDocument();
  });

  it('persists local Kiryana Connect quotation drafts across remounts', async () => {
    mockHealthyBackend();
    const user = userEvent.setup();
    const { unmount } = renderApp('/kiryana');

    await user.type(
      screen.getByLabelText(/Shop name or label/i),
      'Al-Noor Kiryana'
    );
    await user.click(
      screen.getByRole('button', { name: /Save Local Quotation Draft/i })
    );

    expect(await screen.findByText('Al-Noor Kiryana')).toBeInTheDocument();

    unmount();
    renderApp('/kiryana');
    expect(await screen.findByText('Al-Noor Kiryana')).toBeInTheDocument();
  });

  it('keeps Demo Mode isolated and restores normal view when disabled', async () => {
    mockHealthyBackend();
    const user = userEvent.setup();
    renderApp('/settings');

    const demoSwitch = await screen.findByTestId('demo-mode-switch');
    expect(demoSwitch).toHaveAttribute('aria-checked', 'false');

    await user.click(demoSwitch);
    expect(screen.getByTestId('demo-mode-banner')).toBeInTheDocument();

    const sidebar = screen.getByRole('navigation', {
      name: /Primary navigation/i,
    });
    await user.click(within(sidebar).getByRole('link', { name: 'Home' }));
    expect(await screen.findByTestId('monthly-budget-value')).toHaveTextContent(
      'PKR 25,000'
    );
    expect(screen.getByTestId('remaining-budget-value')).toHaveTextContent(
      'PKR 6,500'
    );
    expect(screen.getByTestId('daily-allowance-value')).toHaveTextContent(
      'PKR 541.67'
    );

    // Turn off Demo Mode
    await user.click(screen.getByRole('button', { name: /Turn off Demo/i }));
    expect(screen.queryByTestId('demo-mode-banner')).not.toBeInTheDocument();
    expect(
      await screen.findByText(/Set up your household budget/i)
    ).toBeInTheDocument();
  });

  it('removes synthetic demo data immediately when Demo Mode is disabled on Rashan Rescue', async () => {
    mockHealthyBackend();
    window.localStorage.setItem(STORAGE_KEYS.DEMO_MODE, 'true');
    const user = userEvent.setup();
    renderApp('/rescue');

    expect(await screen.findByTestId('rescue-remaining-budget')).toHaveTextContent(
      'PKR 6,500'
    );

    await user.click(screen.getByRole('button', { name: /Turn off Demo/i }));
    expect(await screen.findByTestId('rescue-remaining-budget')).toHaveTextContent(
      'PKR 0'
    );
  });

  it('switches language to Urdu and applies RTL direction', async () => {
    mockHealthyBackend();
    const user = userEvent.setup();
    renderApp('/');

    expect(document.documentElement.dir).toBe('ltr');
    await user.click(screen.getByTestId('language-toggle'));

    await waitFor(() => {
      expect(document.documentElement.lang).toBe('ur');
      expect(document.documentElement.dir).toBe('rtl');
    });
    expect(
      screen.getByRole('heading', { name: /گھریلو بجٹ اور راشن کا خلاصہ/i })
    ).toBeInTheDocument();
  });

  it('requires explicit confirmation before resetting household preferences', async () => {
    mockHealthyBackend();
    window.localStorage.setItem(
      STORAGE_KEYS.PREFS,
      JSON.stringify({
        onboardingCompleted: true,
        cityId: 'karachi',
        language: 'en',
        householdSize: 6,
        monthlyBudgetPkr: 40000,
        confirmedSpentPkr: 10000,
        budgetResetDate: '2026-12-15',
      })
    );

    const user = userEvent.setup();
    renderApp('/settings');

    await user.click(
      screen.getByRole('button', { name: /Reset Household Preferences/i })
    );
    expect(
      screen.getByRole('dialog', { name: /Reset Household Preferences/i })
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Yes, confirm/i }));
    const stored = JSON.parse(
      window.localStorage.getItem(STORAGE_KEYS.PREFS) || '{}'
    );
    expect(stored.monthlyBudgetPkr).toBe(0);
    expect(stored.cityId).toBe('lahore');
  });

  it('handles backend unavailable state gracefully without breaking UI', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: {
              code: 'service_unavailable',
              message: 'Backend offline',
            },
          }),
          { status: 503, headers: { 'Content-Type': 'application/json' } }
        )
      )
    );

    renderApp('/');
    const banner = await screen.findByTestId('backend-error-banner');
    expect(banner).toHaveTextContent(/Backend unavailable/i);
    expect(banner).toHaveTextContent(/Backend offline \(HTTP 503\)/i);
  });
});
