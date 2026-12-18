import { randomUUID } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { arch, platform, release, version } from 'node:os';
import { chromium } from 'playwright';
import { observeOrigins } from './observe.mjs';
import { startServer } from './server.mjs';
import { renderTable } from './table.mjs';

const timeout = 10_000;
const executablePath = process.env.ORIGIN_LAB_CHROMIUM_EXECUTABLE;
const headless = true;
const chromiumSandbox = true;
const playwrightPackage = JSON.parse(await readFile(new URL(import.meta.resolve('playwright/package.json')), 'utf8'));
const startedAt = new Date().toISOString();
const runId = `${startedAt.replace(/[-:.]/g, '')}-${randomUUID().slice(0, 8)}`;
const directory = new URL(`./results/${runId}/`, import.meta.url);
const cases = [
  { id: 'parent', label: '親自身' },
  { id: 'sandboxed-frame', label: 'A 同じURL、sandboxあり' },
  { id: 'blank-frame', label: 'B 初期 `about:blank`' },
];
const observations = {
  runId,
  startedAt,
  environment: {
    os: { platform: platform(), release: release(), version: version(), arch: arch() },
    nodeVersion: process.version,
    playwrightVersion: playwrightPackage.version,
    browserType: chromium.name(),
    browserSource: executablePath ? 'external executable' : 'Playwright bundled headless shell',
    browserVersion: null,
    headless,
    chromiumSandbox,
  },
  parentHref: null,
  errors: [],
  cases,
};

function errorDetails(stage, error) {
  return { stage, name: error.name, message: error.message };
}

async function collectCase(page, record, parentHref) {
  let stage = 'locate frame';
  try {
    let frame = page.mainFrame();
    if (record.id !== 'parent') {
      const element = await page.locator(`#${record.id}`).elementHandle({ timeout });
      record.iframeAttributes = await element.evaluate((iframe) => ({
        id: iframe.id,
        src: iframe.getAttribute('src'),
        srcdoc: iframe.getAttribute('srcdoc'),
        sandbox: iframe.getAttribute('sandbox'),
      }));
      frame = await element.contentFrame();
      await element.dispose();
      if (!frame) throw new Error(`No frame for #${record.id}`);
    }

    stage = 'wait for expected document';
    const blank = record.id === 'blank-frame';
    const href = blank ? 'about:blank' : parentHref;
    const ready = await frame.waitForFunction(({ href, blank }) => {
      const hasMarker = Boolean(document.getElementById('served-document'));
      return location.href === href && hasMarker === !blank;
    }, { href, blank }, { timeout });
    await ready.dispose();

    stage = 'measure origins';
    record.servedDocumentMarker = await frame.evaluate(() => Boolean(document.getElementById('served-document')));
    const { support, values, error } = await frame.evaluate(observeOrigins, parentHref);
    Object.assign(record, { support, values });
    if (error) record.error = { stage, ...error };
  } catch (error) {
    record.error = errorDetails(stage, error);
  }
}

function assess(record, parentHref) {
  if (record.error) return { id: record.id, status: 'error', error: record.error };
  if (Object.values(record.support).some((type) => type !== 'function')) {
    return { id: record.id, status: 'unsupported', missing: Object.keys(record.support).filter((key) => record.support[key] !== 'function') };
  }

  const blank = record.id === 'blank-frame';
  const sandboxed = record.id === 'sandboxed-frame';
  const parentOrigin = new URL(parentHref).origin;
  const expected = {
    href: blank ? 'about:blank' : parentHref,
    locationOrigin: blank ? 'null' : parentOrigin,
    selfOrigin: sandboxed ? 'null' : parentOrigin,
    urlOpaque: blank,
    documentOpaque: sandboxed,
    urlSameAsParent: !blank,
    documentSameAsParent: !sandboxed,
    urlSameAsDocument: record.id === 'parent',
    servedDocumentMarker: !blank,
  };
  const actual = { ...record.values, servedDocumentMarker: record.servedDocumentMarker };
  if (record.iframeAttributes) {
    Object.assign(expected, { id: record.id, src: sandboxed ? parentHref : null, srcdoc: null, sandbox: sandboxed ? 'allow-scripts' : null });
    Object.assign(actual, record.iframeAttributes);
  }
  const differences = Object.entries(expected)
    .filter(([key, value]) => actual[key] !== value)
    .map(([field, value]) => ({ field, expected: value, observed: actual[field] }));
  return { id: record.id, status: differences.length ? 'mismatch' : 'pass', differences };
}

await mkdir(directory, { recursive: true });
let server;
let browser;
let stage = 'start server';
try {
  server = await startServer();
  observations.serverUrl = server.url;
  stage = 'launch Chromium';
  browser = await chromium.launch({ headless, chromiumSandbox, executablePath, timeout });
  observations.environment.browserVersion = browser.version();
  stage = 'load parent page';
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto(server.url, { timeout });
  observations.parentHref = await page.evaluate(() => location.href);
  for (const record of cases) await collectCase(page, record, observations.parentHref);
} catch (error) {
  const details = errorDetails(stage, error);
  observations.errors.push(details);
  for (const record of cases) record.error ??= details;
} finally {
  for (const [name, resource] of [['browser', browser], ['server', server]]) {
    try {
      await resource?.close();
    } catch (error) {
      observations.errors.push(errorDetails(`close ${name}`, error));
    }
  }
}

const rawPath = new URL('observations.json', directory);
await writeFile(rawPath, `${JSON.stringify(observations, null, 2)}\n`);
const saved = JSON.parse(await readFile(rawPath, 'utf8'));
const assessments = saved.cases.map((record) => assess(record, saved.parentHref));
await writeFile(new URL('assessment.json', directory), `${JSON.stringify(assessments, null, 2)}\n`);
await writeFile(new URL('table.md', directory), renderTable(saved));
console.log(`results/${runId}/`);
for (const { id, status } of assessments) console.log(`${id}: ${status}`);
if (saved.errors.length || assessments.some(({ status }) => status !== 'pass')) process.exitCode = 1;
