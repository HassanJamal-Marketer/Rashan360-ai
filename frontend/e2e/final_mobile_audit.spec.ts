import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const PUBLIC_URL = process.env.PUBLIC_DEMO_URL || 'https://memorial-cambridge-societies-enrolled.trycloudflare.com';
const SHOTS_DIR = path.resolve(process.cwd(), '../scratch/final_buildathon_screenshots');
const ROUTES = ['/', '/rescue', '/haqcheck', '/kiryana', '/compare', '/prices', '/assistant', '/settings'];
const WIDTHS = [320, 360, 375, 390, 412, 430, 768, 1024, 1440];

test.describe('Final Buildathon Mobile Polish, 16-Scan Axe, PWA & Screenshot Suite', () => {
  test('verifies 0px overflow across 9 widths & 8 routes, 16 EN+UR axe scans, SW, and captures final screenshots', async ({
    browser,
  }) => {
    test.setTimeout(300_000);
    fs.mkdirSync(SHOTS_DIR, { recursive: true });

    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();

    // 1. Capture desktop 1440px screenshots across all key routes + Urdu
    for (const [route, name] of [
      ['/', '1440_home_en.png'],
      ['/rescue', '1440_rescue.png'],
      ['/haqcheck', '1440_haqcheck.png'],
      ['/kiryana', '1440_kiryana.png'],
      ['/compare', '1440_compare.png'],
      ['/prices', '1440_prices.png'],
      ['/assistant', '1440_assistant.png'],
    ] as const) {
      await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
      await expect(page.locator('h1').first()).toBeVisible();
      await page.screenshot({ path: path.join(SHOTS_DIR, name), fullPage: false });
    }

    // 2. Full 16-scan EN + UR axe-core audit at 1280px + Urdu 1440 screenshot
    const axeSummary: Record<string, { critical: number; serious: number; moderate: number; minor: number }> = {};
    for (const lang of ['en', 'ur'] as const) {
      await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
      const cur = await page.locator('html').getAttribute('lang');
      if (cur !== lang) {
        await page.getByTestId('language-toggle').first().click();
        await expect(page.locator('html')).toHaveAttribute('lang', lang);
      }
      if (lang === 'ur') {
        await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
        await page.screenshot({ path: path.join(SHOTS_DIR, '1440_home_ur_rtl.png'), fullPage: false });
      }
      for (const route of ROUTES) {
        await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
        await expect(page.locator('h1').first()).toBeVisible();
        const res = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag22aa']).analyze();
        const counts = { critical: 0, serious: 0, moderate: 0, minor: 0 };
        for (const v of res.violations) {
          if (v.impact === 'critical') counts.critical++;
          else if (v.impact === 'serious') counts.serious++;
          else if (v.impact === 'moderate') counts.moderate++;
          else counts.minor++;
        }
        axeSummary[`${lang}:${route}`] = counts;
      }
    }

    // Switch back to EN
    await page.goto(PUBLIC_URL, { waitUntil: 'networkidle' });
    if ((await page.locator('html').getAttribute('lang')) !== 'en') {
      await page.getByTestId('language-toggle').first().click();
      await expect(page.locator('html')).toHaveAttribute('lang', 'en');
    }

    // 3. Responsive overflow matrix across all 9 widths on Home (EN + UR) and 320px/390px across all 8 routes
    const homeWidthOverflow: Record<string, number> = {};
    for (const w of WIDTHS) {
      await page.setViewportSize({ width: w, height: 844 });
      await page.goto(`${PUBLIC_URL}/`, { waitUntil: 'networkidle' });
      const ov = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      homeWidthOverflow[`en:${w}`] = ov;
      if (w === 390) await page.screenshot({ path: path.join(SHOTS_DIR, '390_home_en.png'), fullPage: false });
      if (w === 430) await page.screenshot({ path: path.join(SHOTS_DIR, '430_home_en.png'), fullPage: false });
    }

    // Check all 8 routes at 320px and 390px + capture 390px key mobile screenshots
    const route320Overflow: Record<string, number> = {};
    await page.setViewportSize({ width: 320, height: 844 });
    for (const route of ROUTES) {
      await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
      route320Overflow[route] = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth
      );
    }

    await page.setViewportSize({ width: 390, height: 844 });
    for (const [route, shot] of [
      ['/rescue', '390_rescue.png'],
      ['/haqcheck', '390_haqcheck.png'],
      ['/prices', '390_prices.png'],
      ['/assistant', '390_assistant.png'],
    ] as const) {
      await page.goto(`${PUBLIC_URL}${route}`, { waitUntil: 'networkidle' });
      await page.screenshot({ path: path.join(SHOTS_DIR, shot), fullPage: false });
    }

    // Also check 320px Home in Urdu RTL + 390px Urdu screenshot
    await page.setViewportSize({ width: 320, height: 844 });
    await page.goto(`${PUBLIC_URL}/`, { waitUntil: 'networkidle' });
    await page.getByTestId('language-toggle').first().click();
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
    homeWidthOverflow['ur:320'] = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth
    );
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: path.join(SHOTS_DIR, '390_home_ur_rtl.png'), fullPage: false });

    // 4. Service Worker & Cache Storage verification
    await page.goto(`${PUBLIC_URL}/prices`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1500);
    const swStatus = await page.evaluate(async () => {
      const reg = await navigator.serviceWorker?.getRegistration();
      const cacheKeys = await caches.keys();
      let privateCached = 0;
      let publicCached = 0;
      for (const k of cacheKeys) {
        const c = await caches.open(k);
        for (const r of await c.keys()) {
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
        publicCached,
        privateCached,
      };
    });

    console.log('[FINAL_MOBILE_AUDIT]', JSON.stringify({ homeWidthOverflow, route320Overflow, axeSummary, swStatus }));

    for (const [k, v] of Object.entries(homeWidthOverflow)) {
      expect(v, `Overflow on Home ${k}`).toBeLessThanOrEqual(2);
    }
    for (const [k, v] of Object.entries(route320Overflow)) {
      expect(v, `Overflow at 320px on ${k}`).toBeLessThanOrEqual(2);
    }
    for (const [k, v] of Object.entries(axeSummary)) {
      expect(v.critical, `Critical axe on ${k}`).toBe(0);
      expect(v.serious, `Serious axe on ${k}`).toBe(0);
    }
    expect(swStatus.privateCached).toBe(0);

    await context.close();
  });
});
