import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const SCREENSHOT_DIR = path.resolve('e2e', 'screenshots');

test.describe('Phase 11 PricePulse Analytics E2E Workflow', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test('navigates all 4 PricePulse tabs, creates a personal basket, and verifies zero console/5xx errors', async ({
    page,
  }, testInfo) => {
    const consoleErrors: string[] = [];
    const failedRequests: string[] = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });
    page.on('response', (res) => {
      if (res.status() >= 500) {
        failedRequests.push(`${res.status()} ${res.url()}`);
      }
    });

    // 1. Open /prices (Market Trends tab)
    await page.goto('/prices', { waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();
    await expect(page.getByText(/2026-11-26/).first()).toBeVisible();

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase11-trends.png`),
      fullPage: false,
    });

    // 2. City Comparison tab
    await page.getByRole('button', { name: 'City Comparison' }).click();
    await expect(page.getByText(/Sargodha/i).first()).toBeVisible();

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase11-cities.png`),
      fullPage: false,
    });

    // 3. Personal Inflation tab -> create personal basket & calculate index
    await page.getByRole('button', { name: 'Personal Inflation' }).click();
    await page.getByRole('button', { name: /Confirm & Calculate Personal Inflation/i }).click();
    await expect(page.getByText(/Coverage:/i).first()).toBeVisible();

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase11-inflation.png`),
      fullPage: false,
    });

    // 4. My Spending tab
    await page.getByRole('button', { name: 'My Spending' }).click();
    await expect(page.getByText(/Confirmed Household Spending/i).first()).toBeVisible();

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase11-spending.png`),
      fullPage: false,
    });

    expect(consoleErrors, `Console errors: ${consoleErrors.join('; ')}`).toEqual([]);
    expect(failedRequests, `5xx responses: ${failedRequests.join('; ')}`).toEqual([]);
  });
});
