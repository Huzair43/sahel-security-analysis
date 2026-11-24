const { test, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;
const fs = require('node:fs/promises');

async function visit(page, path = '/') {
    await page.goto(path);
    await expect(page.locator('html')).toHaveClass(/js-ready/);
    if (path === '/') await expect(page.locator('.chart-tools')).toHaveCount(3);
}
async function navigate(page, endpoint) {
    const menu = page.locator('#hamburger');
    if (await menu.isVisible()) await menu.click();
    await page.locator(`.nav-item[data-endpoint="${endpoint}"]`).click();
    await expect(page.locator('#main-content')).toHaveAttribute('data-page', endpoint);
    await expect(page.locator('#main-content')).not.toHaveAttribute('aria-busy', 'true');
}
async function noOverflow(page) {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

async function mockMap(page) {
    const points = [
        { la: 15, lo: -3, co: 'Mali', yr: 2020, dt: '2020-01-01', et: 'Battles', fa: 2, r: 'Region', lc: 'Town A', ac: 'Actor' },
        { la: 16, lo: -2, co: 'Mali', yr: 2023, dt: '2023-01-01', et: 'Battles', fa: 3, r: 'Region', lc: 'Town B', ac: 'Actor' },
        { la: 14, lo: 3, co: 'Niger', yr: 2024, dt: '2024-01-01', et: 'Protests', fa: 0, r: 'Region', lc: 'Town C', ac: 'Actor' },
        { la: 13, lo: -1, co: 'Burkina Faso', yr: 2023, dt: '2023-01-01', et: 'Violence against civilians', fa: 5, r: 'Region', lc: 'Town D', ac: 'Actor' },
    ];
    await page.route('**/api/data/map-points', route => route.fulfill({ json: points }));
    const blankTile = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAIAAAD8GO2jAAAALUlEQVR4nGP8/O0XAy0BE01NH7Vg1IJRC0YtGLVg1IJRC0YtGLVg1IJRC6gIAIzPAyN1kkuLAAAAAElFTkSuQmCC', 'base64');
    await page.route('**tile.openstreetmap.org/**', route => route.fulfill({ contentType: 'image/png', body: blankTile }));
}

test.beforeEach(async ({ page }) => {
    page.applicationErrors = [];
    page.on('pageerror', error => page.applicationErrors.push(error.message));
    await page.route('https://fonts.googleapis.com/**', route => route.abort());
    await page.route('https://fonts.gstatic.com/**', route => route.abort());
});
test.afterEach(async ({ page }) => {
    expect(page.applicationErrors).toEqual([]);
});

test('the overview is readable while the plotting library is still loading', async ({ page }) => {
    let release;
    const held = new Promise(resolve => { release = resolve; });
    await page.route('**/assets/plotly.min.js*', async route => { await held; await route.continue(); });
    const navigation = page.goto('/');
    try {
        await expect(page.getByRole('heading', { name: 'Regional overview' })).toBeVisible();
        await expect(page.locator('.stat-card .value').first()).not.toBeEmpty();
    } finally { release(); }
    await navigation;
    await expect(page.locator('.chart-tools')).toHaveCount(3);
});

test('overview and filters stay coherent across analytical pages', async ({ page, request }) => {
    const monthly = await (await request.get('/api/data/monthly?country=Mali')).json();
    const expected = monthly.filter(row => row.year_month.startsWith('2023')).reduce((total, row) => total + row.incidents, 0);
    await visit(page);
    await page.getByRole('combobox', { name: 'Filter by country' }).selectOption('Mali');
    await expect(page).toHaveURL(/country=Mali/);
    await page.getByRole('combobox', { name: 'Filter by year' }).selectOption('2023');
    await expect(page).toHaveURL(/year=2023/);
    await expect(page.locator('.stat-card .value').first()).toHaveText(expected.toLocaleString('en-US'));
    await expect(page.locator('.country-summary')).toHaveCount(1);
    await navigate(page, 'trends.trends');
    await expect(page.getByRole('combobox', { name: 'Filter by country' })).toHaveValue('Mali');
    await expect(page.getByRole('combobox', { name: 'Filter by year' })).toHaveValue('2023');
    await expect(page.locator('.chart-tools')).toHaveCount(4);
    const names = await page.locator('#tab-incidents .js-plotly-plot').evaluate(graph => graph.data.map(trace => trace.name));
    expect(names).toEqual(['Mali']);
    await noOverflow(page);
});

test('navigation preserves the shell, appearance and browser history', async ({ page }) => {
    let loads = 0;
    page.on('load', () => loads++);
    await visit(page);
    await page.getByRole('button', { name: 'Switch to dark mode' }).click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await navigate(page, 'hotspots.hotspots');
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await expect(page.locator('.chart-tools')).toHaveCount(3);
    expect(loads).toBe(1);
    await page.goBack();
    await expect(page.locator('#main-content')).toHaveAttribute('data-page', 'main.index');
    expect(loads).toBe(1);
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await noOverflow(page);
});

test('page search works with the keyboard', async ({ page }) => {
    await visit(page);
    await page.keyboard.press('Control+k');
    const dialog = page.getByRole('dialog', { name: 'Find a page' });
    await expect(dialog).toBeVisible();
    await page.getByRole('searchbox', { name: 'Search pages' }).fill('bayesian');
    await page.keyboard.press('Enter');
    await expect(page.locator('#main-content')).toHaveAttribute('data-page', 'bayesian.bayesian');
    await expect(dialog).not.toBeVisible();
    await expect(page.getByRole('heading', { name: 'Bayesian analysis', exact: true })).toBeVisible();
    await noOverflow(page);
});

test('tables search, sort, paginate and export the matching records', async ({ page }) => {
    await visit(page);
    const table = page.locator('table[data-interactive-table]');
    await expect(table.locator('tbody tr:visible')).toHaveCount(10);
    await page.getByRole('button', { name: 'Next page', exact: true }).click();
    await expect(page.locator('.table-footer')).toContainText('11–20 of 50');
    const search = page.getByRole('searchbox', { name: 'Search incidents' });
    await search.fill('no-matching-record-xyz');
    await expect(page.locator('.table-empty')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Export table' })).toBeDisabled();
    await search.fill('Mali');
    const countries = await table.locator('tbody tr:visible td:nth-child(2)').allTextContents();
    expect(countries.length).toBeGreaterThan(0);
    expect(countries.every(country => country.trim() === 'Mali')).toBe(true);
    await table.getByRole('button', { name: 'Fatalities', exact: true }).click();
    await table.getByRole('button', { name: 'Fatalities', exact: true }).click();
    const fatalities = (await table.locator('tbody tr:visible td:last-child').allTextContents()).map(Number);
    expect(fatalities).toEqual([...fatalities].sort((a, b) => b - a));
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export table' }).click();
    const download = await downloadPromise;
    const csv = await fs.readFile(await download.path(), 'utf8');
    expect(csv).toContain('"Country"'); expect(csv).toContain('"Mali"'); expect(csv).not.toContain('"Niger"');
    await noOverflow(page);
});

test('trend tabs and enlarged charts are accessible from the keyboard', async ({ page }) => {
    await visit(page, '/trends');
    const incidents = page.getByRole('tab', { name: 'Incidents', exact: true });
    await incidents.focus(); await page.keyboard.press('End');
    await expect(page.getByRole('tab', { name: 'Trend and projection' })).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator('#tab-forecast')).toBeVisible();
    await page.locator('#tab-forecast button[aria-label^="Enlarge"]').click();
    await expect(page.locator('#chart-dialog')).toBeVisible();
    await expect(page.locator('#chart-dialog .js-plotly-plot')).toHaveCount(1);
    await page.keyboard.press('Escape');
    await expect(page.locator('#chart-dialog')).not.toBeVisible();
    await expect(page.locator('#tab-forecast .js-plotly-plot')).toHaveCount(1);
    await noOverflow(page);
});

test('the analyst handles one request at a time and survives navigation', async ({ page }) => {
    let requests = 0;
    await page.route('**/api/chat/status', route => route.fulfill({ json: { available: true, backend: 'groq', model: 'test' } }));
    await page.route('**/api/chat/message', async route => {
        requests++;
        await new Promise(resolve => setTimeout(resolve, 300));
        await route.fulfill({ json: { answer: 'A factual answer with <b>literal text</b>.' } });
    });
    await visit(page);
    const fab = page.locator('#chat-fab');
    if (await fab.isVisible()) await fab.click(); else await page.locator('#chat-trigger').click();
    const input = page.getByRole('textbox', { name: 'Your question' });
    await input.fill('How many incidents in Mali?');
    await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true });
    expect(requests).toBe(0);
    await input.press('Enter'); await input.press('Enter');
    await expect(page.locator('.chat-msg.assistant')).toContainText('A factual answer with <b>literal text</b>.');
    expect(requests).toBe(1);
    await expect(page.locator('.chat-msg.assistant b')).toHaveCount(0);
    await page.getByRole('button', { name: 'Close assistant' }).click();
    await navigate(page, 'trends.trends');
    if (await fab.isVisible()) await fab.click(); else await page.locator('#chat-trigger').click();
    await expect(page.locator('.chat-msg.assistant')).toContainText('A factual answer');
    await page.getByRole('button', { name: 'Clear conversation' }).click();
    await expect(page.locator('.chat-msg.user')).toHaveCount(0);
    await expect(page.locator('#chat-suggestions')).toBeVisible();
    await noOverflow(page);
});

test('map filters, layers, shared views and exports match the selection', async ({ page }) => {
    await mockMap(page);
    await visit(page, '/map?countries=Mali&from=2023&to=2023&layer=heatmap&events=Battles');
    await expect(page.locator('#map-status')).toHaveText('1 incident displayed');
    await expect(page.locator('#map-fatalities')).toHaveText('3');
    expect(await page.locator('#map-div').evaluate(graph => graph.data[0].type)).toBe('densitymap');
    await page.getByRole('button', { name: 'Reset all map filters' }).click();
    await expect(page.locator('#map-status')).toHaveText('4 incidents displayed');
    await page.locator('.chip-label').filter({ hasText: 'Niger' }).click();
    await expect(page.locator('#map-status')).toHaveText('3 incidents displayed');
    await page.getByRole('button', { name: 'Battles', exact: true }).click();
    await expect(page.locator('#map-status')).toHaveText('1 incident displayed');
    const downloadPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Export selection' }).click();
    const download = await downloadPromise;
    const csv = await fs.readFile(await download.path(), 'utf8');
    expect(csv).toContain('"Town D"'); expect(csv).not.toContain('"Town A"');
    await noOverflow(page);
});

test('map zoom supports buttons, gestures and the enlarged view', async ({ page, isMobile }) => {
    test.setTimeout(60000);
    await mockMap(page);
    await visit(page, '/map');
    const zoomIn = page.getByRole('button', { name: 'Zoom in', exact: true });
    const zoomOut = page.getByRole('button', { name: 'Zoom out', exact: true });
    await expect(zoomIn).toBeEnabled();
    const readZoom = () => page.locator('#map-div').evaluate(graph => graph._fullLayout.map._subplot.map.getZoom());
    const initial = await readZoom();
    await zoomIn.click();
    await expect.poll(readZoom).toBeCloseTo(initial + 1, 3);
    await zoomOut.focus(); await page.keyboard.press('Enter');
    await expect.poll(readZoom).toBeCloseTo(initial, 3);
    await zoomIn.dblclick();
    await expect.poll(readZoom).toBeCloseTo(initial + 2, 3);

    const canvas = page.locator('#map-div .maplibregl-canvas');
    await canvas.scrollIntoViewIfNeeded();
    const box = await canvas.boundingBox();
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    const beforeGesture = await readZoom();
    if (isMobile) {
        const session = await page.context().newCDPSession(page);
        const touches = distance => [{ id: 1, x: x - distance, y }, { id: 2, x: x + distance, y }];
        await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: touches(30) });
        for (const distance of [40, 50, 65, 80]) {
            await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: touches(distance) });
            await page.waitForTimeout(40);
        }
        await session.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
        await session.detach();
    } else {
        await page.mouse.move(x, y);
        await page.mouse.wheel(0, -450);
    }
    await expect.poll(readZoom).toBeGreaterThan(beforeGesture + .1);
    await expect.poll(() => page.locator('#map-div').evaluate(graph => graph._fullLayout.map._subplot.map.isMoving())).toBe(false);
    const zoomed = await readZoom();
    await page.locator('.radio-label').filter({ hasText: 'Density' }).click();
    await expect.poll(() => page.locator('#map-div').evaluate(graph => graph.data[0].type)).toBe('densitymap');
    await expect(zoomIn).toBeEnabled();
    await expect.poll(readZoom).toBeCloseTo(zoomed, 2);

    await page.getByRole('button', { name: 'Enlarge the map', exact: true }).click();
    const dialog = page.locator('#chart-dialog');
    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole('button', { name: 'Zoom in', exact: true })).toBeVisible();
    const beforeEnlargedZoom = await readZoom();
    await dialog.getByRole('button', { name: 'Zoom out', exact: true }).click();
    await expect.poll(readZoom).toBeCloseTo(beforeEnlargedZoom - 1, 3);
    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('.map-card #map-zoom-controls')).toBeVisible();
    await expect(page.locator('.map-card #map-div')).toBeVisible();
    await noOverflow(page);
});

test('the custom interface has no automated accessibility violations', async ({ page }) => {
    await visit(page);
    for (const theme of ['light', 'dark']) {
        if (theme === 'dark') await page.getByRole('button', { name: 'Switch to dark mode' }).click();
        const results = await new AxeBuilder({ page }).exclude('.js-plotly-plot').withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
        expect(results.violations.map(item => ({ id: item.id, nodes: item.nodes.map(node => ({ target: node.target, summary: node.failureSummary })) }))).toEqual([]);
    }
});
