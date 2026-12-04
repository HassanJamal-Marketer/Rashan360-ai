import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const PUBLIC_URL = process.env.PUBLIC_DEMO_URL || 'https://cute-face-sealed-ended.trycloudflare.com';
const SHOTS_DIR = path.resolve(process.cwd(), '../scratch/final_uat/screenshots');

test('Check 1 & Check 5: Public MartCompare UI workflow + Final 8-route & SW smoke test', async ({ browser }) => {
  test.setTimeout(120_000);
  fs.mkdirSync(SHOTS_DIR, { recursive: true });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const page = await ctx.newPage();

  // 1. Public MartCompare UI workflow on /compare
  await page.goto(`${PUBLIC_URL}/compare`, { waitUntil: 'networkidle' });
  await expect(page.locator('h1').first()).toBeVisible();
  const compareBtn = page.getByRole('button', { name: /Compare Basket|Compare Prices|Run Comparison/i }).first();
  if (await compareBtn.isVisible().catch(() => false)) {
    await compareBtn.click();
    await page.waitForTimeout(2500);
  }
  await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_06_martcompare_public.png'), fullPage: false });

  // 2. Check /rescue UI & capture screenshot
  await page.goto(`${PUBLIC_URL}/rescue`, { waitUntil: 'networkidle' });
  await expect(page.locator('h1').first()).toBeVisible();
  await page.screenshot({ path: path.join(SHOTS_DIR, 'uat_07_rescue_public.png'), fullPage: false });

  // 3. Final 8-route + SW & private cache exclusion check
  for (const rt of ['/', '/rescue', '/haqcheck', '/kiryana', '/compare', '/prices', '/assistant', '/settings']) {
    await page.goto(`${PUBLIC_URL}${rt}`, { waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();
  }
  const sw = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker?.getRegistration();
    const keys = await caches.keys();
    let priv = 0;
    for (const k of keys) {
      const c = await caches.open(k);
      for (const r of await c.keys()) {
        if (/\/api\/v1\/(household|budget|purchases|pantry|requirements|planner|haqcheck|quotations|assistant|adaptive)/.test(r.url)) priv++;
      }
    }
    return { swState: reg?.active?.state || 'none', priv };
  });
  console.log('[CLOSURE_BROWSER_SMOKE]', JSON.stringify(sw));
  expect(sw.priv).toBe(0);
  await ctx.close();
});
