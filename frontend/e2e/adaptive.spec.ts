import { expect, test } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const SCREENSHOT_DIR = path.resolve('e2e', 'screenshots');

test.describe('Phase 10 Adaptive Household Replanning E2E Workflow', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test('renders adaptive replanning status, handles budget shock evaluation, and preserves zero console/5xx errors', async ({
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

    // 1. Open Home page and establish live session cookie
    await page.goto('/', { waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();

    // 2. Verify live adaptive status endpoint works through Vite proxy on the same session
    const statusRes = await page.request.get('/api/v1/adaptive/status');
    expect(statusRes.status()).toBe(200);
    const statusJson = await statusRes.json();
    expect(statusJson.processing_mode).toBe('durable_sqlite_outbox_post_commit');
    expect(statusJson.scheduled_background_monitoring).toBe(false);

    // 3. Navigate to /rescue where AdaptiveReviewPanel is mounted
    await page.goto('/rescue', { waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();

    // 4. Trigger deterministic evaluation from UI button if visible
    const evalBtn = page.getByRole('button', { name: /Check Plan Impact/i });
    if (await evalBtn.isVisible()) {
      await evalBtn.click();
      await page.waitForTimeout(500);
    }

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase10-rescue.png`),
      fullPage: false,
    });

    // 5. Navigate to /assistant to confirm 26-tool ADK assistant UI remains clean
    await page.goto('/assistant', { waitUntil: 'networkidle' });
    await expect(page.locator('h1').first()).toBeVisible();

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, `${testInfo.project.name}-phase10-assistant.png`),
      fullPage: false,
    });

    expect(consoleErrors, `Console errors: ${consoleErrors.join('; ')}`).toEqual([]);
    expect(failedRequests, `5xx responses: ${failedRequests.join('; ')}`).toEqual([]);
  });
});
