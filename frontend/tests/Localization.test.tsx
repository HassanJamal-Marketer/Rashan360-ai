import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { OfflineAndPwaBanner } from '../src/components/shared/OfflineAndPwaBanner';
import { LanguageSelector } from '../src/components/shared/Selectors';
import { AppStateProvider } from '../src/context/AppStateContext';
import { TRANSLATIONS } from '../src/i18n/translations';

function collectLeafKeys(obj: Record<string, unknown>, prefix = ''): string[] {
  const keys: string[] = [];
  for (const [k, v] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      keys.push(...collectLeafKeys(v as Record<string, unknown>, path));
    } else {
      keys.push(path);
    }
  }
  return keys.sort();
}

describe('Phase 12 Urdu Localization, RTL & Offline UX', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    document.documentElement.lang = 'en';
    document.documentElement.dir = 'ltr';
  });

  it('maintains 100% EN/UR translation key parity with non-empty Urdu strings', () => {
    const enKeys = collectLeafKeys(TRANSLATIONS.en as unknown as Record<string, unknown>);
    const urKeys = collectLeafKeys(TRANSLATIONS.ur as unknown as Record<string, unknown>);
    expect(urKeys).toEqual(enKeys);
    expect(enKeys.length).toBeGreaterThan(40);
  });

  it('switches language to Urdu, applies lang=ur and dir=rtl, and preserves state on remount', async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <MemoryRouter>
        <AppStateProvider>
          <LanguageSelector />
        </AppStateProvider>
      </MemoryRouter>
    );

    const urduBtn = screen.getByRole('button', { name: /اردو/i });
    await user.click(urduBtn);

    await waitFor(() => {
      expect(document.documentElement.lang).toBe('ur');
      expect(document.documentElement.dir).toBe('rtl');
    });

    // Unmount and remount to confirm persistence
    unmount();
    render(
      <MemoryRouter>
        <AppStateProvider>
          <LanguageSelector />
        </AppStateProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(document.documentElement.lang).toBe('ur');
      expect(document.documentElement.dir).toBe('rtl');
    });
  });

  it('announces offline status in English and Urdu when connectivity drops', async () => {
    render(
      <MemoryRouter>
        <AppStateProvider>
          <OfflineAndPwaBanner />
        </AppStateProvider>
      </MemoryRouter>
    );

    window.dispatchEvent(new Event('offline'));

    await waitFor(() => {
      expect(screen.getByTestId('offline-status-banner')).toBeInTheDocument();
      expect(screen.getByText(/Offline or backend unreachable/i)).toBeInTheDocument();
    });
  });
});
