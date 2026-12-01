import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const ROUTES = [
  { path: '/', name: 'home' },
  { path: '/rescue', name: 'rescue' },
  { path: '/haqcheck', name: 'haqcheck' },
  { path: '/kiryana', name: 'kiryana' },
  { path: '/compare', name: 'compare' },
  { path: '/prices', name: 'prices' },
  { path: '/assistant', name: 'assistant' },
  { path: '/settings', name: 'settings' },
];

const SCREENSHOT_DIR = path.resolve('e2e', 'screenshots');

test.describe('Rashan360 AI 8-Route Browser Smoke Tests', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test('loads all 8 routes cleanly with zero console or 5xx network errors', async ({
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

    for (const route of ROUTES) {
      await page.goto(route.path, { waitUntil: 'networkidle' });
      await expect(page.locator('#root')).toBeVisible();
      await expect(page.locator('h1').first()).toBeVisible();

      if (route.name === 'home' || route.name === 'assistant' || route.name === 'haqcheck') {
        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-${route.name}.png`),
          fullPage: false,
        });
      }
    }

    expect(consoleErrors, `Console errors: ${consoleErrors.join('; ')}`).toEqual([]);
    expect(failedRequests, `5xx responses: ${failedRequests.join('; ')}`).toEqual([]);
  });
});
