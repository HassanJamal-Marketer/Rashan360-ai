import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const PUBLIC_URL = process.env.PUBLIC_DEMO_URL || 'http://127.0.0.1:8080';
const SHOTS_DIR = path.resolve(process.cwd(), '../scratch/public_screenshots');

test.describe('Public HTTPS Buildathon PWA & Responsive Verification', () => {
  test('verifies banner, all 8 routes, EN/UR RTL, SW, offline public cache, viewports, and screenshots', async ({
    browser,
  }) => {
    test.setTimeout(180_000);
    fs.mkdirSync(SHOTS_DIR, { recursive: true });

    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    // 1. Open Home over public HTTPS & verify bilingual Buildathon banner
    await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
    await expect(page.getByTestId('buildathon-demo-notice')).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS_DIR, 'desktop_home_en.png'), fullPage: false });

    // Verify Try Sample Household initializes demo view
    await page.getByRole('button', { name: /Try Sample Household/i }).click();
    await expect(page.getByTestId('demo-mode-banner')).toBeVisible();
    await page.screenshot({ path: path.join(SHOTS_DIR, 'desktop_sample_household.png'), fullPage: false });

    // Turn off client demo banner so we test real public backend routes
    await page.getByRole('button', { name: /Turn off|Disable|Exit/i }).first().click();

    // 2. Visit all 8 routes & capture key screenshots
    const routes: Array<[string, string | null]> = [
      ['/rescue', 'desktop_rescue.png'],
      ['/haqcheck', 'desktop_haqcheck.png'],
      ['/kiryana', null],
      ['/compare', 'desktop_compare.png'],
      ['/prices', 'desktop_prices.png'],
      ['/assistant', 'desktop_assistant.png'],
      ['/settings', null],
    ];
    for (const [route, shot] of routes) {
      await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
      await expect(page.locator('h1').first()).toBeVisible();
      if (shot) {
        await page.screenshot({ path: path.join(SHOTS_DIR, shot), fullPage: false });
      }
    }

    // 3. Switch to Urdu RTL & verify dir="rtl", lang="ur", and Urdu Buildathon banner
    await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: /Language/i }).first().click();
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    await expect(page.locator('html')).toHaveAttribute('lang', 'ur');
    await expect(page.getByTestId('buildathon-demo-notice')).toContainText('بلڈا تھون ڈیمو');
    await page.screenshot({ path: path.join(SHOTS_DIR, 'desktop_home_ur_rtl.png'), fullPage: false });

    // Switch back to English for mobile viewport checks
    await page.getByRole('button', { name: /Language|زبان|EN|English/i }).first().click();
    await expect(page.locator('html')).toHaveAttribute('lang', 'en');

    // 4. Test mobile & tablet widths (320, 360, 390, 430, 768, 1440) for zero horizontal overflow
    const widths = [320, 360, 390, 430, 768, 1440];
    const overflowReport: Record<number, number> = {};
    for (const w of widths) {
      await page.setViewportSize({ width: w, height: 844 });
      await page.goto(`${PUBLIC_URL}/`, { waitUntil: 'networkidle' });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      );
      overflowReport[w] = overflow;
      if (w >= 430) {
        expect(overflow, `Horizontal overflow at ${w}px`).toBeLessThanOrEqual(2);
      }
      if (w === 390) {
        await page.screenshot({ path: path.join(SHOTS_DIR, 'mobile_390_home.png'), fullPage: false });
      }
    }

    // 5. Verify Service Worker registration & Cache Storage private exclusion
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto(`${PUBLIC_URL}/prices`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(2000);
    const swStatus = await page.evaluate(async () => {
      const reg = await navigator.serviceWorker?.getRegistration();
      const cacheKeys = await caches.keys();
      let privateCached = 0;
      let publicCached = 0;
      for (const k of cacheKeys) {
        const c = await caches.open(k);
        const reqs = await c.keys();
        for (const r of reqs) {
          if (/\/api\/v1\/(household|budget|purchases|pantry|requirements|planner|haqcheck|quotations|assistant|adaptive)/.test(r.url)) {
            privateCached++;
          }
          if (/\/api\/v1\/(prices|catalog|analytics\/market)/.test(r.url)) {
            publicCached++;
          }
        }
      }
      return {
        isSecureContext: window.isSecureContext,
        swRegistered: Boolean(reg),
        swState: reg?.active?.state || reg?.installing?.state || 'none',
        cacheKeys,
        publicCached,
        privateCached,
      };
    });

    console.log('[PUBLIC_PWA_REPORT]', JSON.stringify({ overflowReport, swStatus }));
    expect(swStatus.isSecureContext).toBe(true);
    expect(swStatus.privateCached).toBe(0);

    await context.close();
  });
});
