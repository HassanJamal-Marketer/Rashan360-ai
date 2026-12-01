import { expect, test } from '@playwright/test';

const PREVIEW_URL = process.env.PWA_PREVIEW_URL || '';

test.describe('Phase 12 Production PWA, Offline Public Cache & Private Cache Security', () => {
  test.skip(!PREVIEW_URL, 'Runs against production vite preview when PWA_PREVIEW_URL is set');

  test('verifies manifest, icons, SW registration, offline public PBS cache, and ZERO private API caching', async ({
    page,
    context,
  }) => {
    // 1. Verify Web App Manifest & Icons
    const manifestRes = await page.request.get(`${PREVIEW_URL}/manifest.webmanifest`);
    expect(manifestRes.status()).toBe(200);
    const manifest = await manifestRes.json();
    expect(manifest.name).toBe('Rashan360 AI');
    expect(manifest.short_name).toBe('Rashan360');
    expect(manifest.display).toBe('standalone');
    expect(manifest.theme_color).toBe('#14532D');
    expect(manifest.icons.length).toBeGreaterThanOrEqual(3);

    for (const icon of manifest.icons) {
      const iconRes = await page.request.get(`${PREVIEW_URL}${icon.src}`);
      expect(iconRes.status(), `Icon ${icon.src} must return 200`).toBe(200);
    }

    // 2. Load app online, wait for Service Worker registration
    await page.goto(`${PREVIEW_URL}/prices`, { waitUntil: 'networkidle' });
    const swRegistered = await page.evaluate(async () => {
      if (!('serviceWorker' in navigator)) return false;
      const reg = await navigator.serviceWorker.ready;
      return Boolean(reg.active);
    });
    expect(swRegistered).toBe(true);

    // 3. Reload once so active SW controls the page, then fetch BOTH public PBS and private endpoints
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByText(/2026-11-26/).first()).toBeVisible();

    // Hit private endpoints via page.evaluate(fetch) so requests pass through the Service Worker!
    const privateStatuses = await page.evaluate(async () => {
      const endpoints = [
        '/api/v1/household',
        '/api/v1/adaptive/status',
        '/api/v1/analytics/baskets',
        '/api/v1/analytics/spending',
      ];
      const results: Record<string, { status: number; cacheControl: string | null }> = {};
      for (const ep of endpoints) {
        const r = await fetch(ep, { credentials: 'include' });
        results[ep] = { status: r.status, cacheControl: r.headers.get('cache-control') };
      }
      return results;
    });

    for (const [ep, info] of Object.entries(privateStatuses)) {
      expect(info.status, `Private endpoint ${ep} status`).toBe(200);
      expect(info.cacheControl || '', `Private endpoint ${ep} must have no-store`).toContain('no-store');
    }

    // 4. Inspect browser Cache Storage: verify public market cached AND ZERO private APIs cached!
    const cacheAudit = await page.evaluate(async () => {
      const names = await caches.keys();
      const entries: Record<string, string[]> = {};
      for (const name of names) {
        const c = await caches.open(name);
        const reqs = await c.keys();
        entries[name] = reqs.map((r) => new URL(r.url).pathname);
      }
      return entries;
    });

    const allCachedPaths = Object.values(cacheAudit).flat();
    const publicCached = allCachedPaths.filter(
      (p) => p.startsWith('/api/v1/analytics/market/') || p.startsWith('/api/v1/prices/')
    );
    expect(publicCached.length, 'Public PBS market responses must be cached').toBeGreaterThan(0);

    const privateLeaks = allCachedPaths.filter((p) =>
      /^\/api\/v1\/(household|planner|haqcheck|quotations|assistant|adaptive|notifications|analytics\/(baskets|spending|budget|purchasing-power|insights))/.test(
        p
      )
    );
    expect(privateLeaks, `Private endpoints MUST NEVER be cached: ${privateLeaks.join(', ')}`).toEqual([]);

    // 5. Disconnect network -> verify offline shell, cached public PBS prices, offline banner, and blocked mutations!
    await context.setOffline(true);
    await page.reload({ waitUntil: 'domcontentloaded' });
    await expect(page.getByTestId('offline-status-banner')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/2026-11-26/).first()).toBeVisible({ timeout: 10000 });

    // Offline financial mutation MUST fail (never succeed or silently queue)
    const offlineMutationFailed = await page.evaluate(async () => {
      try {
        await fetch('/api/v1/adaptive/evaluate', { method: 'POST', credentials: 'include' });
        return false;
      } catch {
        return true;
      }
    });
    expect(offlineMutationFailed).toBe(true);

    // 6. Reconnect and verify normal operation resumes
    await context.setOffline(false);
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.getByText(/2026-11-26/).first()).toBeVisible();
  });
});
