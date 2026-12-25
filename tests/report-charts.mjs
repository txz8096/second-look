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

  // ---- a few weeks of history keeps the last 8 weeks in view, so the chart still has a line to draw ----
  page = await open(scenario('few-sessions'));
  assert.equal((await table(page, 'sessions')).length - 1, 8);
  assert.match(await page.locator('#f-history').innerText(), /^Your saved history starts on Nov 16, 2026, so 3 months shows the 2 weeks since then\./);
  assert.deepEqual(page.errors, []);
  await page.locator('#grp-usage').screenshot({path: path.join(output, 'few-sessions-history-note.png')});
  await page.close();
  // ---- since your last report: the page shows the collector's numbers and works out none of its own (MEL-244) ----
  const GROUP_IDS = {clear: ['restarts', 'briefed', 'corrections', 'retyped', 'refinements'], check: ['checked', 'agentchecked', 'uncheckedships'],
    delegate: ['readheavy'], automate: ['skilled', 'repeats', 'unattended', 'setups', 'parallel'], usage: ['sessions', 'longshare', 'starttokens']};
  // what the collector handed the page, read back out of the report's own source
  const sinceOf = name => JSON.parse(fs.readFileSync(path.join(output, name + '.html'), 'utf8').match(/const SINCE = (\{.*\});\n/)[1]);
  // a cell's number in the collector's unit: a share, corrections per message, tokens loaded
  const shown = (id, text) => {
    const n = parseFloat(text.replace(/,/g, '')) * (/k\b/.test(text) ? 1e3 : /M\b/.test(text) ? 1e6 : 1);
    return /%$/.test(text) ? n / 100 : id === 'corrections' ? n / 10 : id === 'starttokens' ? n / 0.75 : n;
  };
  // a share is printed to the point, corrections to 0.1 per 10 messages, and other numbers to one decimal or two figures
  const near = (a, b, id, text) => Math.abs(a - b) <= (/%$/.test(text) ? 0.0051 : id === 'corrections' ? 0.0051 : Math.max(0.051, Math.abs(b) * 0.03));
  const habits = async name => {
    const page = await open(scenario(name)), out = {};
    for (const g of Object.keys(GROUP_IDS)) {
      // a group with nothing to chart has no question and no panel
      if (!await page.evaluate(g => { const a = document.querySelector(`#habit-questions [data-g="${g}"]`); if (a) a.click(); return !!a && !!document.getElementById('grp-' + g); }, g)) continue;
      out[g] = await page.locator('#grp-' + g).evaluate(p => {
        const since = p.querySelector('.grp-since'), note = since.querySelector('.since-note');
        return {since: !since.hidden, label: since.querySelector('.grp-label').textContent, lead: since.querySelector('.since-sum').textContent,
          head: [...since.querySelectorAll('th')].map(th => th.textContent),
          rows: [...since.querySelectorAll('tbody tr')].map(tr => [tr.dataset.id, tr.classList.contains('differs'), ...[...tr.children].slice(1).map(td => td.textContent)]),
          note: note.hidden ? '' : note.textContent, overallLabel: p.querySelector('.overall-label').hidden ? '' : p.querySelector('.overall-label').textContent,
          sum: p.querySelector('.grp-sum').innerText};
      });
    }
    assert.deepEqual(page.errors, [], name);
    return [page, out];
  };
  const onlyOverview = (name, lead) => {
    for (const [g, v] of Object.entries(lead)) {
      assert.equal(v.since, false, `${name} ${g}: nothing is said about since the last report`);
      assert.equal(v.overallLabel, '', `${name} ${g}: the overview stands alone, so it needs no label`);
      assert.ok(v.sum.length > 20, `${name} ${g}: the overview is there: ${v.sum}`);
    }
  };
  let lead;
  // a later review: every habit with enough sessions on both sides is a row, with the collector's two numbers
  [page, lead] = await habits('full');
  let since = sinceOf('full');
  assert.equal(since.status, 'ok');
  for (const [g, ids] of Object.entries(GROUP_IDS)) {
    const v = lead[g];
    assert.equal(v.since, true, g);
    assert.equal(v.label, 'Since your last report on Nov 16', g);
    assert.deepEqual(v.head, ['Habit', `Since Nov 16 · ${since.sessions_since.toLocaleString('en-US')} sessions`, `Before · ${since.sessions_before.toLocaleString('en-US')} sessions`], g);
    assert.deepEqual(v.rows.map(r => r[0]).sort(), ids.filter(id => since.metrics[id].can_compare).sort(), `${g}: one row per habit the collector compared`);
    for (const [id, differs, a, b] of v.rows) {
      const m = since.metrics[id];
      assert.ok(near(shown(id, a), m.since, id, a) && near(shown(id, b), m.before, id, b), `${id}: the page shows ${a} and ${b}, the collector has ${m.since} and ${m.before}`);
      assert.equal(differs, m.direction !== 'same', `${id}: marked as differing only when the collector says so`);
    }
    const flags = v.rows.map(r => r[1]);
    assert.deepEqual(flags, [...flags].sort((a, b) => b - a), `${g}: habits that differ come first`);
    assert.equal(v.note, '', `${g}: the same apps on both sides, so no app is named`);
    assert.equal(v.overallLabel, 'Overall, last 12 months', g);
    assert.doesNotMatch(v.lead + v.sum, /4 weeks before|last 4 weeks|four weeks/i, `${g}: no 4-week comparison`);
  }
  assert.ok(lead.clear.sum.startsWith('You brief about a third of your new work'), 'the written overview follows');
  assert.equal(lead.delegate.lead, 'Your habits here are about the same as before.');
  // charts keep their line and the latest value: no earlier mark, no "was" or "now", no change line under the chart
  assert.equal(await page.locator('#groups svg text.pt.then').count(), 0);
  assert.equal(await page.locator('#groups .comparison-gap-note, #groups .comparison-gap-copy, #part-1 .bchg').count(), 0);
  for (const text of await page.locator('#groups .grp-read').allTextContents()) assert.doesNotMatch(text, /^(Up|Down)\b/, text);
  for (const text of await page.locator('#groups svg text.pt').allTextContents()) assert.doesNotMatch(text, /^(was|now) /, text);
  assert.equal(await page.locator('#groups .chart:not(.extra) svg text.pt').count() > 0, true, 'the latest value is labeled');
  // textContent reaches closed sections too. The 5-hour limits section has its own week, so it's left out
  assert.doesNotMatch(await page.evaluate(() => [...document.querySelectorAll('#groups .grp-panel > :not(#limits), #part-1 details')].map(e => e.textContent).join(' ')),
    /4 weeks before|4-week window|in parentheses|\bvs /i, 'the Habits page compares no 4-week windows');
  // the time filter changes the overview and leaves the collector's comparison alone
  await range(page, '6 months');
  assert.equal(await page.locator('#grp-usage .grp-since').isVisible(), true);
  assert.equal(await page.locator('#grp-usage .overall-label').innerText(), 'Overall, last 6 months');
  // the collector compared every session, so an app, work or project filter hides its numbers
  await page.locator('#f-source').selectOption('claude_code');
  assert.equal(await page.locator('#groups .grp-since:not([hidden])').count(), 0, 'a filtered view shows no since-your-last-report numbers');
  assert.equal(await page.locator('#groups .overall-label:not([hidden])').count(), 0);
  await page.close();
  // on a phone the table stacks: each side's label and its number share a row without running into each other
  page = await open(scenario('full'), 375);
  assert.equal(await page.locator('#grp-usage .since-table td').evaluateAll(cells => cells.length > 0 && cells.every(td => {
    const v = td.querySelector('.v');
    return !v || (td.scrollWidth <= td.clientWidth && v.getBoundingClientRect().right <= td.getBoundingClientRect().right + 1);
  })), true, 'stacked since-your-last-report cells fit');
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await page.close();

  // a first review has no last report: the overview alone
  [page, lead] = await habits('first-review-year');
  assert.equal(sinceOf('first-review-year').status, 'first_review');
  onlyOverview('first-review-year', lead);
  await range(page, '12 months');
  assert.match(await page.locator('#f-history').innerText(), /^Your saved history starts on Jun 22, 2026, so 12 months shows/);
  await page.close();
  // 5 sessions since the last report are under the 10 a comparison needs: the overview alone, written note included
  [page, lead] = await habits('few-since-last-report');
  since = sinceOf('few-since-last-report');
  assert.deepEqual([since.status, since.sessions_since, 'metrics' in since], ['few_since', 5, false]);
  onlyOverview('few-since-last-report', lead);
  assert.ok(lead.clear.sum.startsWith('You brief about a third of your new work'));
  await page.close();
  // 3 sessions in all
  [page, lead] = await habits('few-sessions');
  onlyOverview('few-sessions', lead);
  await page.close();

  // ---- an app with sessions on one side only is counted, and one sentence names it (MEL-200, MEL-212) ----
  [page, lead] = await habits('app-gone');
  for (const [g, v] of Object.entries(lead)) assert.equal(v.note, 'Grok Build has no sessions since Nov 16.', g);
  await page.close();
  for (const [name, said] of [['one-session-now', 'Codex has sessions only since Nov 16.'], ['one-session-before', 'Codex has no sessions since Nov 16.']]) {
    [page, lead] = await habits(name);
    for (const [g, v] of Object.entries(lead)) {
      assert.equal(v.note, said, `${name} ${g}`);
      // one session of a second app leaves every written overview in place
      assert.ok(v.sum.startsWith(`Written lead for ${g}. Written body for ${g}.`), `${name} ${g}: ${v.sum}`);
    }
    if (name === 'one-session-now') {
      await page.locator('#grp-usage').screenshot({path: path.join(output, 'one-session-now.png')});
      // a filtered view drops the written overview and the comparison, and counts only its own sessions
      await page.locator('#f-source').selectOption('codex');
      assert.doesNotMatch((await page.locator('#groups .grp-sum').allTextContents()).join(' '), /Written lead/);
      assert.equal(await page.locator('#groups .grp-since:not([hidden])').count(), 0);
    }
    await page.close();
  }
  // the main app changed before the last report: both sides are still compared, and the app that stopped is named
  [page, lead] = await habits('apps-swapped');
  for (const [g, v] of Object.entries(lead)) assert.equal(v.note, 'Claude Code has no sessions since Nov 16.', g);
  await page.close();
  // Claude Code deleted its older logs but has sessions on both sides, so no app is named
  [page, lead] = await habits('claude-30-days');
  for (const [g, v] of Object.entries(lead)) { assert.equal(v.since, true, g); assert.equal(v.note, '', g); }
  await page.close();
  // the sentence names at most two habits that differ, the first two rows of the table, and says only what each measure did
  [page, lead] = await habits('more-unattended');
  since = sinceOf('more-unattended');
  const top = lead.automate.rows.filter(r => r[1]).slice(0, 2).map(r => r[0]);
  assert.ok(top.length === 2 && top.every(id => since.metrics[id].direction !== 'same'), top.join());
  assert.equal(lead.automate.lead.split(' and ').length, 2, lead.automate.lead);
  assert.doesNotMatch(lead.automate.lead + lead.automate.sum, /because|lately/);
  await page.close();
  console.log('Chart checks passed. Screenshots: ' + output);
} finally {
  await browser.close();
}
