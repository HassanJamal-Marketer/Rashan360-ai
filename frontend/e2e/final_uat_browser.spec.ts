import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const PUBLIC_URL = process.env.PUBLIC_DEMO_URL || 'https://cute-face-sealed-ended.trycloudflare.com';
const SHOTS_DIR = path.resolve(process.cwd(), '../scratch/final_uat/screenshots');
const OUT_JSON = path.resolve(process.cwd(), '../scratch/final_uat/browser_results.json');
const ROUTES = ['/', '/rescue', '/haqcheck', '/kiryana', '/compare', '/prices', '/assistant', '/settings'];

test.describe('Phase 14.6 Final Browser UAT: Fresh Judge Journey, Offline PWA, EN/UR & Controls', () => {
  test('executes fresh visitor judge journey, offline public cache, private cache exclusion, and captures UAT screenshots', async ({
    browser,
  }) => {
    test.setTimeout(240_000);
    fs.mkdirSync(SHOTS_DIR, { recursive: true });

    const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
    const page = await context.newPage();

    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    const badResponses: Array<{ url: string; status: number }> = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(String(err)));
    page.on('response', (resp) => {
      if (resp.status() >= 400 && !resp.url().includes('nonexistent')) {
        badResponses.push({ url: resp.url(), status: resp.status() });
      }
    });

    // 1. Fresh Visitor Judge Journey: measure time to usable sample household
    const t0 = Date.now();
    await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
    await expect(page.getByTestId('buildathon-demo-notice')).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_01_fresh_home.png'), fullPage: false });

    await page.getByRole('button', { name: /Try Sample Household/i }).click();
    await expect(page.getByTestId('demo-mode-banner')).toBeVisible();
    const timeToSampleMs = Date.now() - t0;
    await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_02_sample_household.png'), fullPage: false });

    // Switch back to live authentic mode for full route & real PBS verification
    await page.getByRole('button', { name: /Turn off|Disable|Exit/i }).first().click();

    // 2. Navigate all 8 routes + test refresh & back/forward
    for (const route of ROUTES) {
      await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
      await expect(page.locator('h1').first()).toBeVisible();
    }
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();
    await page.goBack({ waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();

    // 3. Verify PricePulse clickable official pbs.gov.pk source links & capture screenshot
    await page.goto(`${PUBLIC_URL}/prices`, { waitUntil: 'networkidle' });
    const pbsLinkCount = await page.locator('a[href*="pbs.gov.pk"]').count();
    expect(pbsLinkCount).toBeGreaterThan(0);
    await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_03_prices_with_pbs_links.png'), fullPage: false });

    // 4. Verify Urdu RTL & language persistence across reload
    await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
    await page.getByTestId('language-toggle').first().click();
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    await expect(page.locator('html')).toHaveAttribute('lang', 'ur');
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_04_urdu_rtl_persisted.png'), fullPage: false });
    await page.getByTestId('language-toggle').first().click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');

    // 5. PWA Service Worker + Actual Offline Reload + Reconnection + Private Cache Exclusion
    await page.goto(`${PUBLIC_URL}/prices`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(2000);
    const swBeforeOffline = await page.evaluate(async () => {
      const reg = await navigator.serviceWorker?.getRegistration();
      const keys = await caches.keys();
      let pubCount = 0;
      let privCount = 0;
      for (const k of keys) {
        const c = await caches.open(k);
        for (const r of await c.keys()) {
          if (/\/api\/v1\/(household|budget|purchases|pantry|requirements|planner|haqcheck|quotations|assistant|adaptive)/.test(r.url)) privCount++;
          if (/\/api\/v1\/(prices|catalog|analytics\/market)/.test(r.url)) pubCount++;
        }
      }
      return { isSecureContext: window.isSecureContext, swState: reg?.active?.state || 'none', pubCount, privCount };
    });

    await context.setOffline(true);
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(1500);
    const offlineH1 = await page.locator('h1').first().isVisible();
    await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_05_offline_prices.png'), fullPage: false });
    await context.setOffline(false);
    await page.reload({ waitUntil: 'networkidle' });
    const reconnectedH1 = await page.locator('h1').first().isVisible();

    const report = {
      public_url: PUBLIC_URL,
      time_to_sample_household_ms: timeToSampleMs,
      pbs_clickable_links_on_prices: pbsLinkCount,
      sw_before_offline: swBeforeOffline,
      offline_shell_loaded: offlineH1,
      reconnected_loaded: reconnectedH1,
      console_errors: consoleErrors,
      page_errors: pageErrors,
      bad_responses: badResponses,
    };
    fs.writeFileSync(OUT_JSON, JSON.stringify(report, null, 2), 'utf-8');
    console.log('[FINAL_UAT_BROWSER]', JSON.stringify(report));

    expect(pageErrors.length).toBe(0);
    expect(swBeforeOffline.isSecureContext).toBe(true);
    expect(swBeforeOffline.privCount).toBe(0);
    expect(offlineH1).toBe(true);
    expect(reconnectedH1).toBe(true);

    await context.close();
  });
});
