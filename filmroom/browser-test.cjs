const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { resolve } = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM || undefined,
    args: ['--disable-dev-shm-usage'],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1040 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('requestfailed', request => errors.push(request.url()));
    const url = pathToFileURL(resolve(__dirname, 'dist/index.html')).href;
    await page.goto(url);
    await page.getByRole('heading', { name: 'Original', exact: true }).waitFor();
    assert.equal(await page.locator('.camera').count(), 2);
    assert.equal(await page.locator('svg rect').count(), 6);
    assert.deepEqual(await page.locator('.camera:first-child dd').allTextContents(), ['1', '2', '1']);
    assert.deepEqual(await page.locator('.camera:last-child dd').allTextContents(), ['2', '0', '0']);
    if (process.env.FILMROOM_CAPTURE) {
      await page.screenshot({ path: process.env.FILMROOM_CAPTURE, type: 'jpeg', quality: 82, fullPage: true });
    }
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(':focus').innerText(), 'Skip to frame review');
    await page.keyboard.press('Enter');
    assert.match(page.url(), /#frame-review$/);
    await page.getByRole('navigation', { name: 'Frame reel' }).getByText('Heavy blur', { exact: true }).click();
    await page.getByRole('heading', { name: 'Heavy blur', exact: true }).waitFor();
    assert.equal((await page.locator('.reel [aria-current=page]').innerText()).trim(), '05\nHeavy blur');
    await page.getByRole('link', { name: 'Hide overlays' }).click();
    assert.equal(await page.locator('svg rect').count(), 0);
    assert.equal(await page.locator('.findings li').count(), 6);
    await page.getByRole('link', { name: 'Next frame' }).click();
    await page.getByRole('heading', { name: 'JPEG · 35', exact: true }).waitFor();
    assert.equal(await page.locator('svg rect').count(), 0);
    await page.getByRole('link', { name: 'Show overlays' }).click();
    assert.equal(await page.locator('svg rect').count(), 6);
    await page.getByText('Evidence receipt', { exact: true }).click();
    assert.match(await page.locator('.receipt').innerText(), /ccf983710b8ea31b/);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(url);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    const [a, b] = await page.locator('.camera').evaluateAll(nodes => nodes.map(n => n.getBoundingClientRect().top));
    assert.ok(b > a, 'Mobile comparisons should stack without clipping');
    const imageElements = await page.locator('svg image').count();
    assert.equal(imageElements, 2);
    assert.deepEqual(errors, []);
    if (process.env.FILMROOM_MOBILE_CAPTURE) {
      await page.screenshot({ path: process.env.FILMROOM_MOBILE_CAPTURE, type: 'jpeg', quality: 82, fullPage: true });
    }
    console.log('PASS: original counts, keyboard skip, selected frame, reversible overlay, frame advance, evidence receipt, mobile stack');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
