import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const SCREENSHOT_DIR = path.resolve('e2e', 'screenshots');
const ROUTES = ['/', '/rescue', '/haqcheck', '/kiryana', '/compare', '/prices', '/assistant', '/settings'];

test.describe('Phase 12 Urdu RTL, Accessibility (axe-core), & Responsive Verification', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test('switches to Urdu RTL, verifies zero horizontal overflow, language persistence, and zero critical axe violations across all 8 routes', async ({
    page,
  }, testInfo) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });

    await page.goto('/', { waitUntil: 'networkidle' });

    // Switch to Urdu RTL via header language button
    const langBtn = page.getByRole('button', { name: /Language/i }).first();
    await langBtn.click();

    await expect(page.locator('html')).toHaveAttribute('lang', 'ur');
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');

    // Reload to verify language persistence
    await page.reload({ waitUntil: 'networkidle' });
    await expect(page.locator('html')).toHaveAttribute('lang', 'ur');
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');

    for (const route of ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await expect(page.locator('h1').first()).toBeVisible();

      // Check no unintended horizontal overflow
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth
      );
      expect(overflow, `Horizontal overflow on ${route} (${testInfo.project.name})`).toBeLessThanOrEqual(4);

      // Run axe-core WCAG 2.2 AA scan
      const axeResults = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag22aa'])
        .analyze();
      const critical = axeResults.violations.filter((v) => v.impact === 'critical');
      expect(
        critical,
        `Critical axe violations on ${route}: ${critical.map((c) => c.id).join(', ')}`
      ).toEqual([]);

      if (route === '/' || route === '/prices') {
        const slug = route === '/' ? 'home' : 'prices';
        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase12-urdu-${slug}.png`),
          fullPage: false,
        });
      }
    }

    expect(consoleErrors, `Console errors: ${consoleErrors.join('; ')}`).toEqual([]);
  });
});
