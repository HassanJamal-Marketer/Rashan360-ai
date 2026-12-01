import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const ROUTES = ['/', '/rescue', '/haqcheck', '/kiryana', '/compare', '/prices', '/assistant', '/settings'];

test.describe('Phase 13 Full Accessibility Severity Audit (EN + UR, Critical/Serious/Moderate/Minor)', () => {
  test('audits all 8 routes in English and Urdu and reports all severities', async ({ page }, testInfo) => {
    test.setTimeout(120_000);
    const summary: Record<string, { critical: number; serious: number; moderate: number; minor: number; seriousIds: string[] }> = {};

    for (const lang of ['en', 'ur'] as const) {
      await page.goto('/', { waitUntil: 'networkidle' });
      const currentLang = await page.locator('html').getAttribute('lang');
      if (currentLang !== lang) {
        await page.getByRole('button', { name: /Language/i }).first().click();
        await expect(page.locator('html')).toHaveAttribute('lang', lang);
      }

      for (const route of ROUTES) {
        await page.goto(route, { waitUntil: 'networkidle' });
        await expect(page.locator('h1').first()).toBeVisible();

        const res = await new AxeBuilder({ page })
          .withTags(['wcag2a', 'wcag2aa', 'wcag22aa'])
          .analyze();

        const counts = { critical: 0, serious: 0, moderate: 0, minor: 0, seriousIds: [] as string[] };
        for (const v of res.violations) {
          if (v.impact === 'critical') counts.critical += 1;
          else if (v.impact === 'serious') {
            counts.serious += 1;
            counts.seriousIds.push(`${v.id}(${v.nodes.length})`);
          } else if (v.impact === 'moderate') counts.moderate += 1;
          else counts.minor += 1;
        }
        summary[`${lang}:${route}`] = counts;
        expect(counts.critical, `Critical violations on ${lang}:${route}`).toBe(0);
        expect(counts.serious, `Serious violations on ${lang}:${route}`).toBe(0);
      }
    }

    console.log(`[AXE_AUDIT_${testInfo.project.name}]`, JSON.stringify(summary));
  });
});
