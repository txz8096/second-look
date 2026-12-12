// The Habits & usage charts: what each line and value table says it counts, and where a chart starts when
// saved history begins partway through the chosen range. Run with the same Playwright and Chrome overrides as report-designs.mjs.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const output = process.env.SECOND_LOOK_QA_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-charts-'));
execFileSync(process.execPath, [path.join(here, 'report-scenarios.mjs')], {env: {...process.env, SECOND_LOOK_QA_DIR: output}});
const scenario = name => pathToFileURL(path.join(output, name + '.html')).href;

const browser = await chromium.launch({
  executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true});
const open = async (url, width = 1440) => {
  const page = await browser.newPage({viewport: {width, height: 1000}, reducedMotion: 'reduce'});
  page.errors = [];
  page.on('pageerror', e => page.errors.push(e.message));
  await page.route('https://**/*', r => r.abort());
  await page.goto(url + '#part-1');
  await page.evaluate(() => document.querySelector('#habit-questions [data-g="usage"]').click());
  await page.addStyleTag({content: '.appbar{position:static!important}'});
  return page;
};
const range = async (page, label) => { await page.locator('#f-range').click(); await page.locator('#f-presets button').filter({hasText: label}).click(); };
const table = (page, id) => page.locator(`.chart[data-id="${id}"] .chart-values tr`).evaluateAll(rows => rows.map(r => [...r.children].map(c => c.textContent.trim())));
const axis = page => page.locator('.chart[data-id="sessions"] svg text:not(.ms):not(.pt)').allTextContents();

try {
  // ---- the full sample: a count's line says it's an average, and the table says what each column counts ----
  let page = await open(scenario('full'));
  const chart = page.locator('.chart[data-id="sessions"]');
  assert.match(await chart.locator('.def').first().innerText(), /How many sessions you started each week\. The line is a 4-week average\./);
  assert.doesNotMatch(await page.locator('.chart[data-id="longshare"] .def').first().innerText(), /average/, 'a rate is not an average of weeks');
  let rows = await table(page, 'sessions');
  assert.deepEqual(rows[0], ['Weeks', 'Average per week', 'Sessions in those weeks']);
  // the last row is the chart's "now" number, and it is the 4-week count divided by 4
  const last = rows.at(-1);
  assert.match(last[0], /^\w+ \d+ – \w+ \d+$/, 'a row names the weeks it covers: ' + last[0]);
  assert.equal(Number(last[1]), Math.round(Number(last[2]) / 4), `${last[1]} a week from ${last[2]} sessions`);
  assert.ok((await chart.locator('svg text.pt.now').textContent()).endsWith(last[1]));
  assert.deepEqual((await table(page, 'longshare'))[0], ['Weeks', 'Value over those weeks', 'Sessions in those weeks']);
  // the tooltip says the same
  await chart.scrollIntoViewIfNeeded();
  const hit = chart.locator('svg rect[fill="transparent"]'), box = await hit.boundingBox();
  await hit.hover({position: {x: box.width - 1, y: box.height / 2}});
  assert.match(await chart.locator('.tip').innerText(), new RegExp(`${last[1]} a week on average · ${last[2]} sessions in all`));
  assert.equal(await page.locator('#f-history').isVisible(), false, 'a full year of history has no history note');
  assert.deepEqual(page.errors, []);
  await chart.screenshot({path: path.join(output, 'sessions-average-label.png')});
  await page.close();

  // ---- a reason beside a 4-week count names the week or the kind of session it is about ----
  page = await open(scenario('few-sessions'));
  const reasons = (await Promise.all(['sessions', 'checked', 'briefed', 'restarts'].map(id => table(page, id).catch(() => [])))).flat().map(r => r[1] || '');
  assert.ok(!reasons.some(r => /that week|Too few sessions to show \(/.test(r)), 'no reason leaves its week or its count unnamed: ' + reasons.join(' | '));
  await page.close();
  page = await open(scenario('partial-year'));
  await range(page, '12 months');
  for (const id of ['sessions', 'checked', 'agentchecked', 'uncheckedships']) for (const row of (await table(page, id)).slice(1)) {
    if (/^No sessions in/.test(row[1])) assert.match(row[1], /^No sessions in the week of \w+ \d+$/, row.join(' / '));
    if (/^Only/.test(row[1])) assert.match(row[1], /^Only \d+ [\w ]*sessions? [\w ]*in (this week|these [234] weeks)\. A value needs 5$/, row.join(' / '));
    assert.doesNotMatch(row[1], /that week|Too few sessions to show \(/, row.join(' / '));
  }

  // ---- history that starts partway through the range: the charts start where it does, and one line says why ----
  rows = await table(page, 'sessions');
  assert.equal(rows.length - 1, 23, 'the chart holds the 23 saved weeks');
  assert.match(rows[1][0], /^Jun 22 – Jun 28$/, 'the first row starts at the first saved week: ' + rows[1][0]);
  assert.equal(await page.locator('#f-range-value').innerText(), '12 months');
  assert.equal(await page.locator('#f-history').innerText(),
    'Your saved history starts on Jun 22, 2026, so 12 months shows the 23 weeks since then. Apps clear old sessions, and nothing earlier was left to read.');
  assert.ok(!(await axis(page)).some(t => /Jan|Apr/.test(t)), 'no month from before the history on the axis: ' + await axis(page));
  // the line starts at the plot's left edge
  const d = await page.locator('.chart[data-id="sessions"] svg path[stroke="var(--series)"]').getAttribute('d');
  assert.match(d, /^M36\.0 /, 'the line starts at the left edge: ' + d.slice(0, 20));
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await page.locator('#grp-usage').screenshot({path: path.join(output, 'partial-year-12-months.png')});
  // a range the history fills has no note
  for (const label of ['4 weeks', '3 months', 'All history']) {
    await range(page, label);
    assert.equal(await page.locator('#f-history').isVisible(), false, label);
  }
  await range(page, '6 months');
  assert.match(await page.locator('#f-history').innerText(), /so 6 months shows the 23 weeks since then/);
  assert.deepEqual(page.errors, []);
  await page.close();
  for (const width of [900, 390]) {
    page = await open(scenario('partial-year'), width);
    await range(page, '12 months');
    assert.equal(await page.locator('#f-history').isVisible(), true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `no sideways scroll at ${width}`);
    await page.locator('#grp-usage').screenshot({path: path.join(output, `partial-year-12-months-${width}.png`)});
    await page.close();
  }

  // ---- Claude Code and Codex start after the other apps: each table row is dated by the weeks its value covers ----
  page = await open(scenario('late-sources'));
  await range(page, '12 months');
  const all = (await table(page, 'sessions')).slice(1);
  const weeksIn = label => { const [a, b] = label.split(' – ').map(d => new Date(d + ', 2026')); return Math.round((b - a) / 864e5 + 1) / 7; };
  // a rate sums every week of its window, so its rows carry the same dates and session counts as the all-app chart
  for (const id of ['agentchecked', 'readheavy', 'unattended', 'parallel', 'longshare']) {
    const rows = (await table(page, id)).slice(1);
    assert.deepEqual(rows.map(r => [r[0], r[2]]), all.map(r => [r[0], r[2]]), id);
  }
  // a count averages the weeks since its data began, so from then on its rows start there, and any reason counts the same weeks
  for (const id of ['uncheckedships', 'repeats', 'setups']) for (const row of (await table(page, id)).slice(1)) {
    if (!/^(Nothing to count|No sessions)/.test(row[1])) assert.ok(new Date(row[0].split(' – ')[0] + ', 2026') >= new Date('2026-07-13'), `${id}: ${row.join(' / ')}`);
    const said = row[1].match(/in (this week|these (\d) weeks)/);
    if (said) assert.equal(said[2] ? Number(said[2]) : 1, weeksIn(row[0]), `${id}: ${row.join(' / ')}`);
  }
  // Antigravity's one session is after the last charted day: its row says when, not that nothing was found, and its card says why
  const [said, card] = await page.evaluate(() => {
    const status = [...document.querySelectorAll('#tl-sources .tl-row')].find(r => r.querySelector('.tl-name').textContent === 'Antigravity').querySelector('.tl-status');
    const term = status.querySelector('.term'), tip = term.querySelector('.term-card');
    return [term.firstChild.textContent, tip.textContent];
  });
  assert.equal(said, 'Latest session Dec 3, after the charts end');
  assert.equal(card, 'Antigravity: why its track is emptyThe charts show only complete weeks, Monday to Sunday, so a week with only a few days of sessions doesn’t look like a sudden drop. They end on Nov 29, and Antigravity’s sessions came after that.A review after Dec 6 adds them to the charts.');
  assert.deepEqual(page.errors, []);
  await page.close();

  // ---- a few weeks of history keeps the last 8 weeks in view, so both comparison windows stay on the chart ----
  page = await open(scenario('few-sessions'));
  assert.equal((await table(page, 'sessions')).length - 1, 8);
  assert.match(await page.locator('#f-history').innerText(), /^Your saved history starts on Nov 16, 2026, so 3 months shows the 2 weeks since then\./);
  assert.deepEqual(page.errors, []);
  await page.locator('#grp-usage').screenshot({path: path.join(output, 'few-sessions-history-note.png')});
  await page.close();
  // ---- a chart with no change figure because an app came or went says which app, in plain words (MEL-200) ----
  const leads = async name => {
    const page = await open(scenario(name)), out = {};
    for (const g of await page.locator('#habit-questions a').evaluateAll(a => a.map(x => x.dataset.g))) {
      await page.evaluate(g => document.querySelector(`#habit-questions [data-g="${g}"]`).click(), g);
      out[g] = await page.locator(`#grp-${g} .grp-sum`).innerText();
    }
    assert.deepEqual(page.errors, [], name);
    return [page, out];
  };
  // a first review over a year: Codex began in the last 4 weeks, and the history note starts where the Overview does
  let lead;
  [page, lead] = await leads('first-review-year');
  assert.equal(lead.clear, 'Codex sessions start on Nov 9, so the last 4 weeks aren’t compared with the 4 weeks before.');
  await range(page, '12 months');
  assert.match(await page.locator('#f-history').innerText(), /^Your saved history starts on Jun 22, 2026, so 12 months shows/);
  await page.close();
  // a later review where an app stopped
  [page, lead] = await leads('app-gone');
  assert.equal(lead.clear, 'Grok Build has no sessions in the last 4 weeks, so they aren’t compared with the 4 weeks before.');
  assert.match(lead.check, / Grok Build has no sessions in the last 4 weeks, so some of this isn’t compared with the 4 weeks before\.$/);
  await page.close();
  // a later review with the same apps in both windows says nothing about apps
  [page, lead] = await leads('full');
  for (const [g, text] of Object.entries(lead)) assert.doesNotMatch(text, /coverage|no sessions in the|sessions start on/i, `${g}: ${text}`);
  await page.close();
  console.log('Chart checks passed. Screenshots: ' + output);
} finally {
  await browser.close();
}
