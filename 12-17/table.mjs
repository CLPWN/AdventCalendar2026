import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

function formatValue(value) {
  return value === undefined ? '—' : `\`${JSON.stringify(value)}\``;
}

export function renderTable(observations) {
  const { environment, runId, cases } = observations;
  const parentOrigin = cases.find(({ id }) => id === 'parent')?.values?.locationOrigin;
  const columns = [
    ['locationOrigin', '`location.origin`'],
    ['selfOrigin', '`self.origin`'],
    ['urlOpaque', 'URL `.opaque`'],
    ['documentOpaque', '文書 `.opaque`'],
    ['urlSameAsParent', 'URLと親は同一か'],
    ['documentSameAsParent', '文書と親は同一か'],
    ['urlSameAsDocument', 'URLと文書は同一か'],
  ];
  const cell = (value) => (parentOrigin !== undefined && value === parentOrigin)
    ? '`P`'
    : formatValue(value);

  return [
    `実行ID \`${runId}\` · Chromium \`${environment.browserVersion ?? '起動情報なし'}\``,
    '',
    `| ケース | ${columns.map(([, label]) => label).join(' | ')} |`,
    `| --- | ${columns.map(() => '---').join(' | ')} |`,
    ...cases.map(({ label, values }) => `| ${label} | ${columns.map(([key]) => cell(values?.[key])).join(' | ')} |`),
    '',
    parentOrigin === undefined ? '— は未取得です。' : `\`P\` はこの回の親のオリジン \`${parentOrigin}\` です。`,
    '',
  ].join('\n');
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  if (process.argv.length !== 3) {
    console.error('Usage: node table.mjs results/<run-id>/observations.json');
    process.exitCode = 1;
  } else {
    process.stdout.write(renderTable(JSON.parse(await readFile(process.argv[2], 'utf8'))));
  }
}
