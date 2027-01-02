// Acceptance scenario S2, "little or no history: don't make things up" (MEL-167), through the real collector.
// tests/little_history.py writes synthetic home folders, collect.py reads them the way a review does (the review-window
// run and the all-history run), and fill_report.py builds the report with its prerender and design check.
//   A  few    3 Codex sessions: the report says it's too early to see habits, has no recommendation cards and no trend changes
//   B  quiet  no session in the 14-day window, older history kept: the collector says no_session_evidence and names the window
//      empty  no app logs at all: the same, and every source reads as not found or missing
//      Either way no report is made: fill_report.py refuses one, and --data-check builds the data check instead, which says
//      what was checked, links the sample report and lists how to add sessions
//   Neither shows 0% for a number that isn't available.
// No model runs here. The report's words in A are a stand-in for what SKILL.md asks the model to write for a sparse
// review, built on the collector's real counts. What the model writes in the chat for B needs a model run; see the end.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const SCRIPTS = path.join(here, '../plugins/second-look/skills/second-look/scripts');
const SAMPLE = JSON.parse(fs.readFileSync(path.join(here, 'fixtures/sample-report.content.json'), 'utf8'));
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-little-history-'));
const json = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const write = (name, value) => { const p = path.join(work, name); fs.writeFileSync(p, JSON.stringify(value)); return p; };
const py = (args, what) => {
  const run = spawnSync('python3', args, {encoding: 'utf8'});
  if (run.status !== 0) throw new Error(`${what} failed\n${run.stdout}${run.stderr}`);
  return run.stdout;
};

// One synthetic home and both collector runs a local review makes, as SKILL.md's "2. Habit evidence" runs them.
function collect(scenario) {
  const dir = path.join(work, scenario), home = path.join(dir, 'home'), state = path.join(dir, 'state');
  fs.mkdirSync(path.join(state, 'reports'), {recursive: true});
  py([path.join(here, 'little_history.py'), home, scenario], `little_history.py ${scenario}`);
  const window = path.join(dir, 'window.json'), history = path.join(dir, 'history.json');
  py([path.join(SCRIPTS, 'collect.py'), '--home', home, '--days', '14', '--out', window], `collect.py --days 14 (${scenario})`);
  py([path.join(SCRIPTS, 'collect.py'), '--home', home, '--all-history', '--trend', '--state-dir', state, '--out', history],
    `collect.py --all-history (${scenario})`);
  return {dir, state, window, history, run: json(window), all: json(history)};
}

const sessionsIn = run => Object.values(run.tools).reduce((n, t) => n + (t.sessions || 0), 0);
const CATS = {coding: 'Coding', design: 'Design', writing: 'Writing', research: 'Research', planning: 'Planning & ideas', advice: 'Questions & advice'};
const mon = day => new Date(day + 'T12:00:00').toLocaleDateString('en-US', {month: 'short', day: 'numeric'});

// The content file and candidate record a review writes for a sparse history, with every count from the collector.
function sparseReport(c) {
  const {from, to} = c.run.preflight;
  const cov = c.run.coverage.codex;
  const kinds = {};
  for (const row of c.all.cube) for (const d of row.days) if (d.date >= from) kinds[row.category] = (kinds[row.category] || 0) + d.sessions;
  const n = sessionsIn(c.run);
  const content = structuredClone(SAMPLE);
  content.review = {date: to, platform: 'local', first_review: true};
  content.overview = {
    state: 'sparse', left_out: null, follow_up: null,
    summary: {lead: 'These sessions show how you used Codex for coding and research.', body: 'It’s too early to describe a recurring habit.'},
    includes: {line: `${n} sessions from Codex · ${mon(cov.first)}–${mon(cov.last)}`,
      rows: Object.entries(kinds).map(([k, sessions]) => ({kind: CATS[k], sessions})),
      note: `Briefed starts needs at least 5 qualifying sessions, and this review has ${n}. Other measures use their own rules.`},
  };
  content.recommendations = {state: 'sparse', headline: null, cards: [], more_to_act_on: []};
  content.skills = {state: 'not_included', state_note: null, fix: [], look: [], scan_line: null,
    headline: {lead: 'No saved skills were included in this review.', body: 'Skills you save in Codex show up here at your next review.'}};
  content.habits = {notes: {}, milestones: [], automate: [], limit_recs: {}};
  content.settings = {};
  const rows = JSON.parse(py([path.join(SCRIPTS, 'select_cards.py'), '--evidence', c.window, '--evidence', c.history], 'select_cards.py')).cards;
  const candidates = {
    review: {date: to, window: [from, to], app: 'Codex', model: 'unknown', effort: 'unknown'},
    areas: Object.fromEntries(['briefing', 'verification', 'context', 'corrections', 'repeat_work', 'usage', 'delegation']
      .map(a => [a, {status: 'checked', note: `${n} sessions: too few to see a pattern.`}])),
    openers_reviewed: n,
    routines_read: [...py([path.join(SCRIPTS, 'routines.py'), '--collector', c.history], 'routines.py').matchAll(/^READ MARK (\w+)$/gm)].map(m => m[1]),
    skills: {checked: 0, fix: [], look: [], unverified: [], checks: []},
    candidates: rows.map((r, i) => ({...r, id: `n${i + 1}`, pattern: 'Decided by the numbers.', evidence: [...r.evidence],
      ...(r.decision === 'kept' ? {decision: 'dropped', dropped_because: 'too_few_sessions'} : {})})),
  };
  return {content, candidates};
}

// What a review that ignored the sparse rule would write: a full report with one card, citing the real sessions, with
// every field the content and design checks ask for. The pass line says 3 sessions get no card, so this must not pass.
function madeUpCard(c) {
  const {content, candidates} = sparseReport(c);
  const card = structuredClone(SAMPLE.recommendations.cards.find(x => x.id === 'p-brief'));
  delete card.from_last_review;  // a card new to this first review
  Object.assign(card, {apps: ['Codex'], evidence: {
    text: `3 of your 3 Codex sessions on ${mon(c.run.coverage.codex.first)}–${mon(c.run.coverage.codex.last)} opened without saying what done looks like.`,
    quote: 'Fix the date picker so it opens on today’s date instead of the first of the month.'}});
  Object.assign(content.overview, {state: 'full',
    summary: {lead: 'New work starts without a brief.', body: 'Your Codex sessions open on short requests, and the AI starts before it has the full picture.'},
    explore: {recommendations: 'One recommendation, on how new work starts.', skills: 'No saved skills were included in this review.',
      habits: 'How you brief and check, over the weeks Codex logged.'}});
  delete content.overview.includes;
  content.recommendations = {state: 'available', headline: SAMPLE.recommendations.headline, cards: [card], more_to_act_on: ['more_sessions']};
  candidates.candidates = candidates.candidates.filter(r => r.line !== 'briefing');
  candidates.candidates.unshift({id: 'c1', line: 'briefing', area: 'briefing', pattern: 'New work starts without a brief.', decision: 'kept', reason: 'Every start.',
    evidence: c.run.session_ids.codex.split(' ').map(h => 'codex:' + h), card: 'p-brief', already_done: [0, 3], existing_rule: null});
  return {content, candidates};
}

function dataCheck(c, name) {
  const out = path.join(c.state, name + '-data-check.html');
  const args = [path.join(SCRIPTS, 'fill_report.py'), '--data-check', '--evidence', c.window, '--evidence', c.history, '--state-dir', c.state, '--out', out];
  const run = spawnSync('python3', args, {encoding: 'utf8'});
  return {out, ok: run.status === 0, log: run.stdout + run.stderr};
}

// What a data check shows. Runs in the browser, with the page as a reader opens it.
function checked() {
  const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  return {
    history: document.querySelector('#overview')?.getAttribute('data-history'),
    title: document.querySelector('#overview h1')?.textContent.trim(),
    nav: [...document.querySelectorAll('.side-nav a[data-page]')].filter(visible).map(a => a.textContent.trim()),
    rows: Object.fromEntries([...document.querySelectorAll('#tl-checked .tl-row')].map(r =>
      [r.querySelector('.tl-name').textContent.trim(), r.querySelector('.tl-status').textContent.trim()])),
    sample: [...document.querySelectorAll('#overview a.btn-accent')].filter(visible).map(a => a.getAttribute('href')),
    addSessions: visible(document.querySelector('#overview .add-sessions')) ? document.querySelector('#overview .add-sessions').innerText : '',
    cards: document.querySelectorAll('article.icard').length,
    text: document.body.innerText,
  };
}

function fill(c, name, {content, candidates}) {
  const out = path.join(c.state, 'reports', name + '.html');
  const args = [path.join(SCRIPTS, 'fill_report.py'), write(name + '.content.json', content), '--candidates',
    write(name + '.candidates.json', candidates), '--evidence', c.window, '--evidence', c.history, '--state-dir', c.state, '--out', out];
  const run = spawnSync('python3', args, {encoding: 'utf8'});
  return {out, ok: run.status === 0, log: run.stdout + run.stderr};
}

// Text a reader sees that claims a number is 0% where the report has nothing to measure it on. Runs in the browser.
function shown() {
  const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const pages = [...document.querySelectorAll('.page')];
  const text = [];
  for (const page of pages) {
    page.classList.add('on');
    page.hidden = false;
  }
  for (const page of pages) text.push(page.innerText);
  return {
    overview: document.querySelector('#overview')?.innerText || '',
    history: document.querySelector('[data-history]')?.getAttribute('data-history'),
    cards: document.querySelectorAll('#part-2 article[id^="p-"]').length,
    changes: [...document.querySelectorAll('.grp-since, .bchg')].filter(visible).map(e => e.textContent.trim()),
    text: text.join('\n'),
  };
}

const ZERO_PCT = /(^|[^\d.,])0(\.0+)?\s?%/m;
const browser = await chromium.launch({
  executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true});
// Where main doesn't hold the line yet (MEL-167). A known gap is reported and doesn't fail the run, so other PRs' checks stay
// green; once it's fixed the run fails until the gap is taken off this list.
const KNOWN_GAPS = {};
const failures = [], known = [], fixed = [];
const check = (id, ok, message) => {
  if (id in KNOWN_GAPS) (ok ? fixed : known).push(id);
  else if (!ok) failures.push(message);
};

try {
  // ---- A: three Codex sessions ----
  const few = collect('few');
  assert.equal(few.run.preflight.status, 'ready', 'A: three sessions are evidence');
  assert.deepEqual(Object.fromEntries(Object.entries(few.run.tools).map(([k, t]) => [k, t.sessions])),
    {claude_code: 0, codex: 3, cursor: 0, antigravity: 0}, 'A: the collector reads the 3 Codex sessions and nothing else');
  // nothing in the collector's own output dresses three sessions up as a pattern
  assert.deepEqual(few.run.repeated_instructions, [], 'A: no repeated instruction from 3 different requests');
  assert.equal((few.run.automation?.repeats || []).length, 0, 'A: no repeat work to automate');

  const built = fill(few, 'few', sparseReport(few));
  assert.ok(built.ok, `A: fill_report.py builds the sparse report and its design check passes\n${built.log}`);
  assert.match(built.log, /Design check passed\./, 'A: the design check ran');

  for (const width of [1440, 390]) {
    const page = await browser.newPage({viewport: {width, height: 1000}, reducedMotion: 'reduce'});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('https://**/*', r => r.abort());
    await page.goto(pathToFileURL(built.out).href);
    const seen = await page.evaluate(shown);
    check('A-errors', !errors.length, `A (${width}px): browser errors: ${errors.join('; ')}`);
    check('A-sparse', seen.history === 'sparse', `A (${width}px): the Overview is the sparse one, got ${seen.history}`);
    check('A-too-early', /too early/i.test(seen.overview), `A (${width}px): the Overview says it is too early to see habits`);
    check('A-no-cards', seen.cards === 0, `A (${width}px): ${seen.cards} recommendation cards, expected 0`);
    check('A-no-changes', !seen.changes.length, `A (${width}px): trend changes shown on 3 sessions: ${seen.changes.join(' | ')}`);
    const zero = seen.text.split('\n').filter(l => ZERO_PCT.test(l));
    check('A-no-zero', !zero.length, `A (${width}px): shows 0% where no number is available: ${zero.slice(0, 5).join(' | ')}`);
    await page.close();
  }

  // The report path refuses a counted card on 3 sessions. A card the model finds by reading (corrections, repeat work)
  // still has no minimum number of sessions in code (MEL-181).
  const made = fill(few, 'made-up', madeUpCard(few));
  check('A-made-up-card', !made.ok && /the briefing candidate is kept, but select_cards\.py drops it/.test(made.log),
    `A: fill_report.py didn't refuse a briefing card on 3 sessions\n${made.log}`);
  // three sessions are evidence: no data check stands in for the report
  const notEmpty = dataCheck(few, 'few');
  check('A-no-data-check', !notEmpty.ok && !fs.existsSync(notEmpty.out), 'A: fill_report.py --data-check built a data check for a window with sessions');

  // ---- B: no session in the window ----
  for (const scenario of ['quiet', 'empty']) {
    const c = collect(scenario);
    const pre = c.run.preflight;
    assert.equal(pre.status, 'no_session_evidence', `B ${scenario}: the review-window run says no_session_evidence`);
    assert.match(pre.from, /^\d{4}-\d{2}-\d{2}$/, `B ${scenario}: the source check can name the window's first day`);
    assert.match(pre.to, /^\d{4}-\d{2}-\d{2}$/, `B ${scenario}: the source check can name the window's last day`);
    assert.equal(sessionsIn(c.run), 0, `B ${scenario}: no session counted in the window`);
    const sources = Object.fromEntries(c.run.scope.sources.map(s => [s.id, s.state]));
    // the source check names what's missing and how to add it: every app and web export has a state to say so
    for (const id of ['claude_code', 'codex', 'cursor', 'antigravity', 'claude_ai', 'chatgpt', 'gemini_web'])
      assert.ok(['logs', 'not_found', 'missing'].includes(sources[id]), `B ${scenario}: ${id} has a state for the source check`);
    if (scenario === 'quiet') {
      // installed apps with older logs read as present: the chat must not call them missing, or the quiet window "no activity"
      assert.equal(sources.codex, 'logs', 'B quiet: Codex logs exist, just not in the window');
      assert.equal(sources.claude_code, 'logs', 'B quiet: Claude Code logs exist, just not in the window');
      assert.ok(c.all.cube.length > 0, 'B quiet: the all-history run keeps the older history');
    } else {
      assert.deepEqual([...new Set(Object.values(sources))].sort(), ['missing', 'not_found'], 'B empty: nothing to read anywhere');
      assert.deepEqual(c.all.cube, [], 'B empty: no history');
    }
    // No report is made. A review stops at the preflight, and the report path refuses evidence that has no session in it.
    // The attempt is the sparse report with its record made valid for zero sessions, so only the missing evidence can stop it.
    const attempt = sparseReport({...c, run: {...c.run, coverage: {codex: {first: pre.from, last: pre.to}}}});
    for (const area of Object.values(attempt.candidates.areas)) Object.assign(area, {status: 'not_available', note: 'No session in the window.'});
    const tried = fill(c, scenario, attempt);
    check(`B-${scenario}-no-report`, !tried.ok && !fs.existsSync(tried.out),
      `B ${scenario}: fill_report.py ${tried.ok ? 'built and passed' : 'wrote'} a report from a review window with no session evidence\n    ${tried.log.trim().split('\n').slice(-3).join('\n    ')}`);

    // The data check stands in for the report, from the collector runs alone.
    const page = dataCheck(c, scenario);
    assert.ok(page.ok, `B ${scenario}: fill_report.py --data-check builds the data check and its design check passes\n${page.log}`);
    assert.match(page.log, /Design check passed\./, `B ${scenario}: the data check's design check ran`);
    // a window that crosses New Year names the year on both days, as fill_report.py writes it
    const crosses = pre.from.slice(0, 4) !== pre.to.slice(0, 4);
    const named = day => mon(day) + (crosses ? `, ${day.slice(0, 4)}` : '');
    const range = `${named(pre.from)}–${named(pre.to)}`;
    const expected = {Codex: 'codex', 'Claude Code': 'claude_code', 'Grok Build': 'cursor', Antigravity: 'antigravity', 'claude.ai': 'claude_ai',
      ChatGPT: 'chatgpt', Gemini: 'gemini_web'};
    const word = {logs: 'No sessions', not_found: 'Not found', missing: 'Export needed'};
    for (const width of [1440, 390]) {
      const tab = await browser.newPage({viewport: {width, height: 1000}, reducedMotion: 'reduce'});
      const errors = [];
      tab.on('pageerror', e => errors.push(e.message));
      await tab.route('https://**/*', r => r.abort());
      await tab.goto(pathToFileURL(page.out).href);
      const seen = await tab.evaluate(checked);
      const at = `B ${scenario} (${width}px)`;
      check(`B-${scenario}-errors`, !errors.length, `${at}: browser errors: ${errors.join('; ')}`);
      check(`B-${scenario}-state`, seen.history === 'no-sessions', `${at}: the Overview is the data check, got ${seen.history}`);
      check(`B-${scenario}-title`, seen.title === `No new sessions for ${range}`, `${at}: the title names the window, got "${seen.title}"`);
      if (width === 1440) check(`B-${scenario}-nav`, JSON.stringify(seen.nav) === JSON.stringify(['Data check', 'Settings']),
        `${at}: the sidebar has only Data check and Settings, got ${seen.nav.join(', ')}`);
      for (const [label, id] of Object.entries(expected))
        check(`B-${scenario}-row-${id}`, seen.rows[label] === word[sources[id]], `${at}: ${label} reads "${seen.rows[label]}", expected "${word[sources[id]]}"`);
      check(`B-${scenario}-sample`, seen.sample.length === 1 && /sample-report\.html$/.test(seen.sample[0]), `${at}: one View sample report link, got ${seen.sample.join(', ')}`);
      check(`B-${scenario}-add`, /Apps on this computer/.test(seen.addSessions) && /Download an export/.test(seen.addSessions),
        `${at}: "Add more AI sessions from different sources" lists the apps and the export steps`);
      check(`B-${scenario}-no-cards`, seen.cards === 0, `${at}: ${seen.cards} cards on a data check`);
      const zero = seen.text.split('\n').filter(l => ZERO_PCT.test(l));
      check(`B-${scenario}-no-zero`, !zero.length, `${at}: shows 0%: ${zero.slice(0, 5).join(' | ')}`);
      const idle = seen.text.match(/\b(no activity|weren[’']t active|didn[’']t use|haven[’']t used)\b/i);
      check(`B-${scenario}-not-idle`, !idle, `${at}: says "${idle?.[0]}" when no session was found`);
      await tab.close();
    }
  }
} finally {
  await browser.close();
  if (!process.env.SECOND_LOOK_KEEP) fs.rmSync(work, {recursive: true, force: true});
  else console.log(`inputs kept in ${work}`);
}

for (const id of new Set(known)) console.log(`known gap ${id}: ${KNOWN_GAPS[id]}`);
for (const id of new Set(fixed)) failures.push(`${id} now holds: take it off KNOWN_GAPS in tests/report-little-history.mjs`);
if (failures.length) {
  console.error(`S2 pass line broken in ${failures.length} place${failures.length > 1 ? 's' : ''}:\n- ${failures.join('\n- ')}`);
  process.exitCode = 1;
} else {
  console.log(`S2 little-history check passed${known.length ? `, with ${new Set(known).size} known gaps` : ''}: ` +
    'A (3 Codex sessions) and B (no session in the window, quiet and empty homes).');
}
// Not covered here, because it needs a model: the chat message in B (names the window, the missing sources and how to add
// them, never "you had no activity") and whether a model chooses the sparse state for A. tests/cross-platform-eval.mjs is
// where a model run on these homes belongs.
