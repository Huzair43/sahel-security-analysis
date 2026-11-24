const { defineConfig, devices } = require('@playwright/test');
const { existsSync } = require('node:fs');
const python = existsSync('.venv/bin/python') ? '.venv/bin/python' : existsSync('.venv/Scripts/python.exe') ? '.venv/Scripts/python.exe' : 'python';
module.exports = defineConfig({
    testDir: './tests/ui',
    fullyParallel: true,
    workers: 2,
    timeout: 45000,
    expect: { timeout: 15000 },
    reporter: [['list']],
    use: {
        baseURL: 'http://127.0.0.1:5052',
        reducedMotion: 'reduce',
        trace: 'retain-on-failure',
        screenshot: 'only-on-failure',
        launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined },
    },
    projects: [
        { name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } },
        { name: 'mobile', use: { ...devices['Pixel 7'], viewport: { width: 390, height: 844 } } },
    ],
    webServer: {
        command: `${python} -m flask --app run:app run --host 127.0.0.1 --port 5052 --no-reload`,
        url: 'http://127.0.0.1:5052/api/data/summary',
        timeout: 60000,
        reuseExistingServer: false,
        env: { CHAT_BACKEND: 'groq', GROQ_API_KEY: '' },
    },
});
