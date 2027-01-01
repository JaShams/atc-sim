const { test, expect } = require('@playwright/test');

test('explores sample traffic, plays ticks and imports a trace', async ({ page }) => {
  await page.goto('/index.html');
  await expect(page.getByRole('status')).toHaveText('Sample replay');
  await page.getByRole('button', { name: /DAL482/ }).click();
  await expect(page.locator('.aircraft-glance')).toContainText('DAL482');
  await page.getByRole('button', { name: 'Next tick' }).click();
  await expect(page.getByLabel('Time', { exact: true })).toHaveValue('1');
  await page.getByRole('button', { name: 'Play replay' }).click();
  await expect(page.getByLabel('Time', { exact: true })).not.toHaveValue('1');
  await page.getByRole('button', { name: 'Pause replay' }).click();
  await page.getByLabel('Trace JSONL').setInputFiles({
    name: 'test.jsonl', mimeType: 'text/plain',
    buffer: Buffer.from(JSON.stringify({ time: 0, state: { aircraft: {}, airport: {} } }))
  });
  await expect(page.getByRole('status')).toHaveText('test.jsonl');
  await expect(page.locator('.tick-readout')).toContainText('1 / 1');
  await page.getByRole('button', { name: 'Open sample replay' }).click();
  await expect(page.locator('button.track')).toHaveCount(8);
});
