// Render a generated report headless, screenshot each page, and flag obvious failures:
// browser errors, a visible chart with nothing drawn and no reason given, a visible table with no rows,
// a page with no content, and a date in the tab title.
//   node tests/report-render-check.mjs ~/.second-look/reports/2026-12-03.html
// With no path it checks every scenario from report-scenarios.mjs. Run with the same Playwright and
// Chrome overrides as report-designs.mjs. Screenshots go to SECOND_LOOK_QA_DIR or a new temp folder.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const output = process.env.SECOND_LOOK_QA_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-render-'));
fs.mkdirSync(output, {recursive: true});

let reports = process.argv.slice(2).map(p => path.resolve(p.replace(/^~(?=\/)/, os.homedir())));
if (!reports.length) {
  const scenarios = path.join(output, 'scenarios');
  execFileSync(process.execPath, [path.join(here, 'report-scenarios.mjs')], {env: {...process.env, SECOND_LOOK_QA_DIR: scenarios}});
  reports = fs.readdirSync(scenarios).filter(f => f.endsWith('.html')).sort().map(f => path.join(scenarios, f));
}
for (const report of reports) if (!fs.existsSync(report)) { console.error(`No report at ${report}`); process.exit(2); }

const PAGES = [
  ['overview', 'Overview'],
  ['part-2', 'Recommendations'],
  ['part-3', 'Skills'],
  ['part-1', 'Habits & usage'],
  ['settings', 'Settings'],
  ['scope-details', 'Report sources'],
];
const DATE = /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}\b|\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\/\d{1,2}(\/\d{2,4})?\b|\b(19|20)\d{2}\b/i;

// What the visible part of the page shows. Runs in the browser.
function inspect() {
  const shown = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const page = document.querySelector('.page.on');
  const problems = [];
  if (!page) return ['no page is on show'];
  if (page.innerText.trim().length < 40) problems.push(`#${page.id} is nearly empty`);
  // A page change moves focus to the main area. An outline there draws a pink line down the page: this script
  // changes pages without a click, which the browser counts as keyboard focus, so a keyboard reader gets the same.
  const main = document.getElementById('main');
  if (main && document.activeElement === main && getComputedStyle(main).outlineStyle !== 'none') problems.push(`#${page.id}: the main area shows a focus outline, a pink line around the page`);
  // A first review of the most recent sessions gives every page one section that says what wasn't read and how to read it,
  // in place of the recurring-review suggestion: in the chart card on the Overview, last on every other page.
  if (/"first_review": \{"from"/.test(document.documentElement.innerHTML)) {
    const ends = [...page.querySelectorAll('.older-end')].filter(shown);
    if (ends.length !== 1) problems.push(`#${page.id} shows ${ends.length} older-sessions sections, expected 1`);
    else {
      const card = page.id === 'overview' && page.querySelector(':scope > .work-mix');
      if (card && shown(card)) {
        if (card.lastElementChild !== ends[0]) problems.push(`#${page.id}: the older-sessions section isn't the last thing in the chart card`);
      } else if (page.lastElementChild !== ends[0]) problems.push(`#${page.id}: the older-sessions section isn't the last thing on the page`);
      const line = ends[0].querySelector('.try-older h4')?.textContent || '';
      if (!/^Your first review stays short .* Read your older sessions for the whole year$/.test(line)) problems.push(`#${page.id}: older-sessions line says "${line}"`);
      const button = ends[0].querySelector('.fix-approve');
      if (!button && !/read my older sessions/.test(ends[0].innerText)) problems.push(`#${page.id}: the older-sessions section offers no way to read them`);
      if (button && !/^(Open in |Copy prompt$)/.test(button.textContent)) problems.push(`#${page.id}: older-sessions button says "${button.textContent}"`);
    }
    if ([...page.querySelectorAll('.schedule-end')].some(shown)) problems.push(`#${page.id} still shows the recurring-review suggestion`);
    // the section under the Overview chart already says what wasn't read, so the chart carries no panel for those weeks
    if ([...page.querySelectorAll('.work-mix-gap')].some(shown)) problems.push(`#${page.id}: the Overview chart repeats the older-sessions section in a panel`);
  } else if (page.querySelector('.older-end')) problems.push(`#${page.id} has an older-sessions section in a report that read everything`);
  for (const chart of page.querySelectorAll('.chart')) {
    if (!shown(chart)) continue;
    const name = chart.dataset.id || chart.querySelector('h3')?.textContent.trim() || 'unnamed';
    const reason = chart.querySelector('.gapnote, .scope-out');
    if (reason && reason.textContent.trim()) continue;
    const marks = [...chart.querySelectorAll('svg path, svg polyline, svg line, svg circle, svg rect, .chart-mark, .btrack > span, table.heat td')]
      .filter(m => m.getAttribute('fill') !== 'transparent' && !m.closest('.chart-values'))
      .filter(m => { const r = m.getBoundingClientRect(); return r.width > 0 || r.height > 0; });
    const plot = chart.querySelector('svg, .chart-plot, table.heat');
    if (!plot || !marks.length) problems.push(`chart "${name}" draws nothing and gives no reason`);
    else if (plot.getBoundingClientRect().height < 4) problems.push(`chart "${name}" has no height`);
  }
  for (const table of page.querySelectorAll('table')) {
    if (!table.getClientRects().length) continue; // hidden with display: none
    const body = table.tBodies.length ? [...table.tBodies].flatMap(b => [...b.rows]) : [...table.rows].slice(1);
    if (!body.length) problems.push(`table "${table.caption?.textContent.trim() || table.id || table.closest('[id]')?.id || 'unnamed'}" has no rows`);
  }
  return problems;
}

const browser = await chromium.launch({
  executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true});
let failed = 0;
// Reports are checked a few at a time, each in its own page. One after another, the 23 scenarios took 153 to 169
// seconds, and the check runner stops a check at 180.
const AT_ONCE = Number(process.env.SECOND_LOOK_RENDER_AT_ONCE) || 4;
try {
  const check = async report => {
    const name = path.basename(report, '.html');
    const dir = path.join(output, name);
    fs.mkdirSync(dir, {recursive: true});
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}, reducedMotion: 'reduce'});
    const errors = [];
    page.on('pageerror', e => errors.push(`uncaught: ${e.message}`));
    // aborted outside requests log "Failed to load resource"; those say nothing about the report
    page.on('console', m => { if (m.type() === 'error' && !/^https?:/.test(m.location().url)) errors.push(`console: ${m.text()}`); });
    await page.route(/^https?:/, r => r.abort());
    await page.goto(pathToFileURL(report).href);
    await page.addStyleTag({content: '.appbar{position:static!important}'});

    const problems = [];
    const title = await page.title();
    if (DATE.test(title)) problems.push(`tab title has a date: "${title}"`);
    if (!title.trim()) problems.push('tab title is empty');

    const shots = [];
    const visit = async (id, label, file) => {
      await page.evaluate(id => goTo(id), id);
      await page.evaluate(() => document.querySelectorAll('.more-charts').forEach(b => b.click()));
      for (const p of await page.evaluate(inspect)) problems.push(`${label}: ${p}`);
      const shot = path.join(dir, file + '.png');
      if (id === 'scope-details') await page.locator('#scope-details').screenshot({path: shot});
      else await page.screenshot({path: shot, fullPage: true});
      shots.push(shot);
    };
    for (const [id, label] of PAGES) {
      if (id !== 'part-1') { await visit(id, label, id === 'scope-details' ? 'report-sources' : id); continue; }
      // a sampled claude.ai report keeps Habits & usage as one explanation: no questions, filters, charts or tables
      if (await page.locator('#overview[data-history="sampled"]').count()) {
        await visit('part-1', label, 'habits');
        const stray = await page.evaluate(() => [...document.querySelectorAll('#part-1 :is(.filters, .chart, table, #groups), #habit-questions')].filter(el => el.getClientRects().length).length);
        if (stray) problems.push('Habits & usage: a sampled report still shows filters, charts, tables or questions');
        if (!await page.locator('.habits-sampled .as-chat .as-row').count()) problems.push('Habits & usage: a sampled report shows no export steps');
        continue;
      }
      // each Habits question shows its own charts
      const groups = await page.locator('#habit-questions [data-g]').evaluateAll(as => as.map(a => [a.dataset.g, a.textContent.trim()]));
      if (!groups.length) problems.push('Habits & usage: no questions to open');
      await visit('part-1', label, 'habits');
      for (const [g, question] of groups) {
        await page.locator(`#habit-questions [data-g="${g}"]`).click();
        await page.evaluate(() => document.querySelectorAll('.more-charts').forEach(b => b.click()));
        for (const p of await page.evaluate(inspect)) problems.push(`${label} › ${question}: ${p}`);
        const shot = path.join(dir, `habits-${g}.png`);
        await page.screenshot({path: shot, fullPage: true});
        shots.push(shot);
      }
    }
    problems.unshift(...errors);
    await page.close();

    return {problems, lines: [`${problems.length ? 'FAIL' : 'PASS'}  ${report}`, ...problems.map(p => `      ${p}`), `      ${shots.length} screenshots in ${dir}`]};
  };
  const results = new Array(reports.length);
  let next = 0;
  await Promise.all(Array.from({length: Math.min(AT_ONCE, reports.length)}, async () => {
    while (next < reports.length) { const i = next++; results[i] = await check(reports[i]); }
  }));
  // printed in the reports' order, whichever finished first
  for (const r of results) {
    for (const line of r.lines) console.log(line);
    if (r.problems.length) failed++;
  }
} finally {
  await browser.close();
}

// Is the installed skill behind this checkout? Reviews run the installed copy, not the repo.
const revision = file => { try { return JSON.parse(fs.readFileSync(file, 'utf8')).revision; } catch { return null; } };
const repo = revision(path.join(root, 'plugins/second-look/skills/second-look/revision.json'));
const installed = revision(path.join(os.homedir(), '.agents/skills/second-look/revision.json'));
if (installed == null) console.log(`Installed skill: none at ~/.agents/skills/second-look (repo is revision ${repo})`);
else if (installed < repo) console.log(`Installed skill: revision ${installed} is behind this checkout's ${repo}. Reinstall before judging a new report.`);
else console.log(`Installed skill: revision ${installed} (this checkout: ${repo})`);

console.log(`\n${reports.length - failed} of ${reports.length} reports passed. Screenshots: ${output}`);
process.exitCode = failed ? 1 : 0;
