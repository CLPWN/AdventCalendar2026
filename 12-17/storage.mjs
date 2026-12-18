import assert from 'node:assert/strict';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const siteA = 'https://a.test';
const siteB = 'https://b.test';
const feature = 'ThirdPartyStoragePartitioning';
const prefix = '--disable-features=';
const playwrightPackage = JSON.parse(await readFile(new URL(import.meta.resolve('playwright/package.json')), 'utf8'));

async function measureChain(browser, middleOrigin) {
  const context = await browser.newContext();
  try {
    const pages = new Map([
      [siteA + '/top', `<iframe src="${middleOrigin}/middle"></iframe>`],
      [middleOrigin + '/middle', `<iframe src="${siteA}/leaf"></iframe>`],
      [siteA + '/leaf', '<title>leaf</title>'],
    ]);
    await context.route('**/*', route => {
      const html = pages.get(route.request().url());
      if (html === undefined) return route.abort();
      return route.fulfill({ contentType: 'text/html', body: '<!doctype html>' + html });
    });
    const page = await context.newPage();
    await page.goto(siteA + '/top');
    const [middle] = page.mainFrame().childFrames();
    const [leaf] = middle.childFrames();
    assert.equal(middle.url(), middleOrigin + '/middle');
    assert.equal(leaf.url(), siteA + '/leaf');
    await page.evaluate(() => localStorage.setItem('color', 'blue'));
    const leafValues = await leaf.evaluate(topUrl => {
      const valueBeforeWrite = localStorage.getItem('color');
      localStorage.setItem('color', 'green');
      return {
        origin: self.origin,
        sameOriginAsTop: Origin.from(self).isSameOrigin(Origin.from(topUrl)),
        valueBeforeWrite,
        valueAfterWrite: localStorage.getItem('color'),
      };
    }, page.url());
    const topAfterWrite = await page.evaluate(() => localStorage.getItem('color'));
    return { topUrl: page.url(), middleUrl: middle.url(), leafUrl: leaf.url(), leaf: leafValues, topAfterWrite };
  } finally {
    await context.close();
  }
}

async function measureBrowser(override = {}) {
  const browser = await chromium.launch({
    headless: true,
    chromiumSandbox: true,
    args: ['--enable-automation', ...(override.replacement ? [override.replacement] : [])],
    ignoreDefaultArgs: override.original ? [override.original] : [],
  });
  try {
    const session = await browser.newBrowserCDPSession();
    const flags = (await session.send('Browser.getBrowserCommandLine')).arguments;
    const disabledLists = flags.filter(flag => flag.startsWith(prefix));
    assert.equal(disabledLists.length, 1, 'Expected one disabled-feature list in pinned Playwright');
    const [disabledList] = disabledLists;
    const disabled = disabledList.slice(prefix.length).split(',');
    return {
      browserVersion: browser.version(),
      disabledList,
      partitioningInDisabledList: disabled.includes(feature),
      cases: [await measureChain(browser, siteA), await measureChain(browser, siteB)],
    };
  } finally {
    await browser.close();
  }
}

const startedAt = new Date().toISOString();
const standard = await measureBrowser();
assert.ok(standard.partitioningInDisabledList, 'This comparison expects the Playwright 1.60.0 default');
const original = standard.disabledList;
const replacement = prefix + original.slice(prefix.length).split(',').filter(name => name !== feature).join(',');
const adjusted = await measureBrowser({ original, replacement });
assert.equal(adjusted.disabledList, replacement);
const results = { startedAt, playwrightVersion: playwrightPackage.version, standard, adjusted };
const base = fileURLToPath(new URL('./results/', import.meta.url));
await mkdir(base, { recursive: true });
const directory = await mkdtemp(base + startedAt.replace(/[-:.]/g, '') + '-');
const path = directory + '/storage.json';
await writeFile(path, JSON.stringify(results, null, 2) + '\n');
console.log(path);

const saved = JSON.parse(await readFile(path, 'utf8'));
const rows = [];
for (const [key, label] of [
  ['standard', 'Playwright 既定の無効化リスト'],
  ['adjusted', `\`${feature}\` をリストから除外`],
]) {
  for (const c of saved[key].cases) {
    const middle = new URL(c.middleUrl).hostname;
    rows.push([label, middle, c.leaf.sameOriginAsTop, c.leaf.valueBeforeWrite, c.topAfterWrite]);
  }
}
const table = [
  '| 起動条件 | 中間のサイト | 内側と外側は同一オリジンか | 内側が最初に読んだ値 | 内側が書いた後に外側が読んだ値 |',
  '| --- | --- | --- | --- | --- |',
  ...rows.map(([mode, host, ...values]) =>
    '| ' + [mode, '`' + host + '`', ...values.map(value => '`' + JSON.stringify(value) + '`')].join(' | ') + ' |'),
].join('\n') + '\n';
await writeFile(directory + '/table.md', table);
console.log(table);
for (const group of [saved.standard, saved.adjusted]) {
  for (const c of group.cases) {
    const partitioned = !group.partitioningInDisabledList && new URL(c.middleUrl).origin === siteB;
    assert.equal(c.leaf.sameOriginAsTop, true);
    assert.equal(c.leaf.valueBeforeWrite, partitioned ? null : 'blue');
    assert.equal(c.leaf.valueAfterWrite, 'green');
    assert.equal(c.topAfterWrite, partitioned ? 'blue' : 'green');
  }
}
