// Compare Second Look reports made in different apps from the same history ("Same evidence, same numbers"
// in AGENTS.md). Two or more reports, or a folder of them:
//   node tests/report-compare.mjs ~/Documents/second-look-reviews/cross-app-2026-12-08/
//   node tests/report-compare.mjs claude-code.html codex.html claude-ai.html
// With no path it tests itself on reports built by report-scenarios.mjs.
//
// Where to keep the reports and how to get one out of each app: docs/cross-app-reports.md.
//
// What it compares, for every pair of reports:
// - Mismatch: a number the scripts compute differs for the same source and the same days. It reads the data
//   fill_report.py writes into the report (CUBE: sessions, corrections and the rest per app, day and kind of
//   work; LIMITS; SCOPE's retention setting) and, when both reports have a .evidence.json beside them for the
//   same window, that file's numbers.
// - Different coverage: a source one report could read and the other couldn't, or read over other dates
//   (claude.ai can't open local logs; an export added later). Those numbers aren't compared.
// - Judgment differences: counts the model decides, such as recommendation cards and skill rows. The same app
//   run twice gives different counts, so these never fail the comparison.
// And for each report on its own:
// - Out of place: text that doesn't belong where it sits, such as a long block in Settings or profile notes
//   outside "Notes for your next review". The baseline is the report template's own pages.
// Wording is never compared: no number is read from a sentence.
//
// Exits 1 on a mismatch or text out of place. Run with Playwright installed, or SECOND_LOOK_PLAYWRIGHT
// pointing to its module, and SECOND_LOOK_CHROME to override the Chrome path, as report-render-check.mjs does.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const TEMPLATE = path.resolve(here, '../plugins/second-look/skills/second-look/report-template.html');

const SOURCE_NAMES = {claude_ai: 'claude.ai', claude_code: 'Claude Code', codex: 'Codex', cursor: 'Grok Build',
  antigravity: 'Antigravity', chatgpt: 'ChatGPT', gemini_web: 'Gemini'};
const PAGE_NAMES = {overview: 'Overview', 'part-2': 'Recommendations', 'part-3': 'Skills', 'part-1': 'Habits & usage', settings: 'Settings'};
// evidence fields that describe the run, not the history
const RUN_FIELDS = new Set(['generated', 'note', 'session_ids', 'label_samples', 'unchecked_samples', 'installed_skills',
  'unused_skills_this_window', 'context_files', 'projects', 'scope', 'limits', 'preflight']);
// limits fields that depend on when this app last ran a review
const REVIEW_FIELDS = new Set(['since_review', 'review_from']);
// profile and log lines (SKILL.md "Files"): they belong in ~/.second-look, or on claude.ai in "Notes for your next review"
const PROFILE = /^# Second Look profile|^## \d{4}-\d{2}-\d{2} \(covers|^(Run|Snapshot): |\buser profile\b/im;
const MIN_BLOCK = 600; // the longest text block a page allows is twice its longest in the template, and at least this

// ---------- reading a report ----------

function constant(html, name, file) {
  const m = html.match(new RegExp(`^\\s*const ${name} = (.*);\\s*$`, 'm'));
  if (!m) throw new Error(`${file}: no ${name} in the report. Is it a Second Look report?`);
  try { return JSON.parse(m[1]); } catch {
    throw new Error(`${file}: ${name} isn't filled in (${m[1].slice(0, 40)}). The sample report can't be compared.`);
  }
}

const sidecar = (file, kind) => {
  const p = file.replace(/\.html$/, `.${kind}.json`);
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return null; }
};

function readReport(file) {
  const html = fs.readFileSync(file, 'utf8');
  const scope = constant(html, 'SCOPE', file);
  const candidates = sidecar(file, 'candidates');
  const sources = scope.sources || [];
  const web = sources.some(s => s.state === 'not_readable' || s.state === 'sampled');
  const ran = sources.find(s => s.review_app);
  const app = candidates?.review?.app || (web ? 'claude.ai' : ran ? SOURCE_NAMES[ran.id] || ran.id : 'unknown app');
  return {file, name: path.basename(file), app, web, end: constant(html, 'END', file), cube: constant(html, 'CUBE', file),
    scope, limits: constant(html, 'LIMITS', file), evidence: sidecar(file, 'evidence')};
}

// ---------- dates ----------

const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const later = (...days) => days.filter(Boolean).sort().at(-1);
const earlier = (...days) => days.filter(Boolean).sort()[0];

// ---------- comparing the data ----------

// Can one source's numbers be compared? null when they can; otherwise why not.
function coverageGap(sa, sb) {
  if (!sa || !sb) return `listed in ${sa ? 'the first' : 'the second'} report only`;
  for (const [s, which] of [[sa, 'first'], [sb, 'second']]) if (s.read_issue) return `the ${which} report couldn't read it: ${s.read_issue}`;
  if (sa.state !== sb.state) return `${sa.state} in the first report, ${sb.state} in the second`;
  if (sa.state === 'logs' || sa.state === 'export') return null;
  if (sa.state === 'sampled') return `sampled in both (${sa.sessions ?? '?'} vs ${sb.sessions ?? '?'} sessions): a sample isn't the same evidence`;
  return 'none'; // missing, not_found or not_readable in both: nothing to compare and nothing to say
}

// Sum a cube into {"source|date|category": {field: n}} for the days inside each source's span.
function dailyTotals(cube, spans) {
  const totals = {};
  const add = (key, row) => {
    const t = totals[key] ||= {};
    for (const [k, v] of Object.entries(row)) if (typeof v === 'number') t[k] = (t[k] || 0) + v;
  };
  for (const row of cube) {
    const span = spans[row.source];
    if (!span) continue;
    if (Array.isArray(row.days)) {
      for (const day of row.days) if (day.date >= span.from && day.date <= span.to) add(`${row.source}|${day.date}|${row.category}`, day);
    } else if (row.week >= span.from && addDays(row.week, 6) <= span.to) {
      add(`${row.source}|week of ${row.week}|${row.category}`, row);
    }
  }
  return totals;
}

// JSON with sorted keys and without the fields that depend on this app's last review, at any depth
const stable = v => JSON.stringify(v, (k, x) => x && typeof x === 'object' && !Array.isArray(x)
  ? Object.fromEntries(Object.keys(x).filter(key => !REVIEW_FIELDS.has(key)).sort().map(key => [key, x[key]])) : x);
const short = v => { const s = stable(v); return s.length > 60 ? s.slice(0, 57) + '…' : s; };

// Every number or true/false in a value, by path.
function leaves(value, prefix = '', out = {}) {
  if (typeof value === 'number' || typeof value === 'boolean') out[prefix] = value;
  else if (Array.isArray(value)) value.forEach((v, i) => leaves(v, `${prefix}[${i}]`, out));
  else if (value && typeof value === 'object') {
    for (const [k, v] of Object.entries(value)) if (!RUN_FIELDS.has(k)) leaves(v, prefix ? `${prefix}.${k}` : k, out);
  }
  return out;
}

function compareData(a, b) {
  const mismatch = [], coverage = [], compared = [];
  const byId = r => Object.fromEntries((r.scope.sources || []).map(s => [s.id, s]));
  const sa = byId(a), sb = byId(b);
  const through = earlier(addDays(a.end, 6), addDays(b.end, 6));
  if (a.end !== b.end) coverage.push(`charts run through ${addDays(a.end, 6)} vs ${addDays(b.end, 6)}: compared through ${through}`);

  const spans = {};
  for (const id of [...new Set([...Object.keys(sa), ...Object.keys(sb)])]) {
    const gap = coverageGap(sa[id], sb[id]);
    const name = SOURCE_NAMES[id] || id;
    if (gap === 'none') continue;
    if (gap) { coverage.push(`${name}: ${gap}`); continue; }
    const from = later(sa[id].cut, sb[id].cut) || '0000-01-01';
    if ((sa[id].cut || null) !== (sb[id].cut || null)) {
      coverage.push(`${name}: data starts ${sa[id].cut || 'with the oldest session'} vs ${sb[id].cut || 'with the oldest session'}: compared from ${from}`);
    }
    const to = earlier(through, sa[id].to, sb[id].to);
    if (sa[id].state === 'export' && sa[id].to !== sb[id].to) coverage.push(`${name}: export runs to ${sa[id].to} vs ${sb[id].to}: compared through ${to}`);
    spans[id] = {from, to};
    compared.push(name);
  }

  // CUBE: one line per source, day, kind of work and field
  const ta = dailyTotals(a.cube, spans), tb = dailyTotals(b.cube, spans);
  for (const key of [...new Set([...Object.keys(ta), ...Object.keys(tb)])].sort()) {
    const [source, date, category] = key.split('|');
    const fa = ta[key] || {}, fb = tb[key] || {};
    for (const field of [...new Set([...Object.keys(fa), ...Object.keys(fb)])]) {
      const x = fa[field] || 0, y = fb[field] || 0;
      if (x !== y) mismatch.push(`${SOURCE_NAMES[source] || source} ${date} ${category}: ${field} ${x} vs ${y}`);
    }
  }

  // SCOPE: the retention setting both reports read
  const ra = a.scope.retention_days, rb = b.scope.retention_days;
  if (ra != null && rb != null && ra !== rb) mismatch.push(`Claude Code log retention: ${ra} vs ${rb} days`);

  // LIMITS: the same week, for apps both reports read
  if (!a.limits || !b.limits) {
    if (a.limits || b.limits) coverage.push(`limits: in the ${a.limits ? 'first' : 'second'} report only`);
  } else if (a.limits.from !== b.limits.from || a.limits.to !== b.limits.to) {
    coverage.push(`limits: week of ${a.limits.from} vs ${b.limits.from}`);
  } else {
    const apps = r => Object.fromEntries((r.limits.apps || []).map(x => [x.id, x]));
    const la = apps(a), lb = apps(b);
    for (const id of Object.keys(spans)) {
      if (!la[id] && !lb[id]) continue;
      const name = SOURCE_NAMES[id] || id;
      if (!la[id] || !lb[id]) { mismatch.push(`limits ${name}: in the ${la[id] ? 'first' : 'second'} report only`); continue; }
      for (const field of [...new Set([...Object.keys(la[id]), ...Object.keys(lb[id])])]) {
        if (REVIEW_FIELDS.has(field)) continue;
        const x = field === 'hits' ? [...(la[id].hits || [])].map(stable).sort() : la[id][field];
        const y = field === 'hits' ? [...(lb[id].hits || [])].map(stable).sort() : lb[id][field];
        if (stable(x) !== stable(y)) mismatch.push(`limits ${name}: ${field} ${field === 'hits' ? `${x.length} vs ${y.length} hits` : `${short(x)} vs ${short(y)}`}`);
      }
    }
  }

  // The review-window run saved beside each report: only when both cover the same days
  const ea = a.evidence, eb = b.evidence;
  if (ea && eb) {
    const wa = `${ea.preflight?.from}…${ea.preflight?.to}`, wb = `${eb.preflight?.from}…${eb.preflight?.to}`;
    if (wa !== wb) coverage.push(`review-window evidence: ${wa} vs ${wb}, not compared`);
    else {
      // per-app numbers for apps both read; the totals only when both read the same apps
      const logs = r => (r.scope.sources || []).filter(s => s.state === 'logs' && !s.read_issue).map(s => s.id).sort().join();
      const sameApps = logs(a) === logs(b);
      const pa = leaves(ea), pb = leaves(eb);
      for (const key of [...new Set([...Object.keys(pa), ...Object.keys(pb)])].sort()) {
        const app = key.match(/^(?:tools|coverage|project_coverage)\.([a-z_]+)/)?.[1];
        if (app ? !spans[app] : !sameApps) continue;
        if (pa[key] !== pb[key]) mismatch.push(`review-window evidence ${key}: ${pa[key] ?? 'none'} vs ${pb[key] ?? 'none'}`);
      }
      if (!sameApps) coverage.push('review-window evidence: the reports read different apps, so only per-app numbers were compared');
    }
  }
  return {mismatch, coverage, compared};
}

// ---------- the rendered page: model-decided counts and text out of place ----------

// Runs in the browser. The blocks each page is made of. Inside a block, fill_report.py adds and drops parts as
// the data needs, so only the page's own blocks are checked; text inside them is held to a length and to PROFILE.
function pageShape() {
  const keys = el => [el.id && '#' + el.id, el.classList[0] ? '.' + el.classList[0] : el.tagName.toLowerCase()].filter(Boolean);
  const shapes = {};
  for (const page of document.querySelectorAll('.part.page')) {
    const blocks = new Set();
    for (const child of page.children) {
      for (const k of keys(child)) blocks.add(k);
    }
    shapes[page.id] = {blocks: [...blocks]};
  }
  return shapes;
}

// Runs in the browser with one page on show: its visible blocks and its visible text.
function visibleOnPage(id) {
  const keys = el => [el.id && '#' + el.id, el.classList[0] ? '.' + el.classList[0] : el.tagName.toLowerCase()].filter(Boolean);
  const shown = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const page = document.getElementById(id);
  const blocks = [];
  for (const child of page.children) {
    if (!shown(child)) continue;
    blocks.push({keys: keys(child), text: child.innerText.trim().slice(0, 80)});
  }
  const texts = [...page.querySelectorAll('p, li, td, th, pre, dd, blockquote, figcaption, h1, h2, h3, h4, summary')]
    .filter(el => shown(el) && !el.closest('#review-log'))
    .map(el => el.innerText.trim()).filter(Boolean);
  return {blocks, texts};
}

// Runs in the browser. Counts the model decides.
function judged() {
  const rows = heading => {
    const h = [...document.querySelectorAll('#part-3 .sec-head h3')].find(x => x.textContent.trim() === heading);
    const box = h?.closest('section') || h?.parentElement?.parentElement;
    return box ? box.querySelectorAll('tbody tr').length : 0;
  };
  const log = document.getElementById('review-log');
  return {
    counts: {
      'recommendation cards': document.querySelectorAll('#part-2 section.try[id]:not(.try-inline)').length,
      'recommendations state': document.getElementById('part-2')?.dataset.findingsState ?? 'none',
      'Skills to fix rows': rows('Skills to fix'),
      'Worth a look rows': rows('Worth a look'),
      'skills state': document.getElementById('part-3')?.dataset.skillsState ?? 'none',
      'repeat-work rows': document.querySelectorAll('.auto-row').length,
    },
    notes: log ? {hidden: log.hidden, text: log.querySelector('pre')?.textContent.trim() || ''} : null,
  };
}

async function openPage(browser, file) {
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}, reducedMotion: 'reduce'});
  await page.route(/^https?:/, r => r.abort());
  await page.goto(pathToFileURL(file).href);
  return page;
}

async function templateBaseline(browser) {
  const page = await openPage(browser, TEMPLATE);
  const shapes = await page.evaluate(pageShape);
  for (const id of Object.keys(shapes)) {
    await page.evaluate(id => goTo(id), id);
    const {blocks, texts} = await page.evaluate(visibleOnPage, id);
    shapes[id].blocks = [...new Set([...shapes[id].blocks, ...blocks.flatMap(b => b.keys)])];
    shapes[id].longest = Math.max(0, ...texts.map(t => t.length));
  }
  await page.close();
  return shapes;
}

async function inspectReport(browser, report, baseline) {
  const page = await openPage(browser, report.file);
  const out = [];
  const {counts, notes} = await page.evaluate(judged);
  for (const id of Object.keys(baseline)) {
    if (!await page.locator(`#${id}`).count()) continue;
    await page.evaluate(id => goTo(id), id);
    const where = PAGE_NAMES[id] || id;
    const {blocks, texts} = await page.evaluate(visibleOnPage, id);
    const allowed = new Set(baseline[id].blocks);
    // a block is known by its id or its kind (first class): cards get new ids, so a known kind is enough
    for (const b of blocks) if (!b.keys.some(k => allowed.has(k))) out.push(`${where}: a block the template doesn't have (${b.keys.join(' ')}): "${b.text}"`);
    const limit = Math.max(MIN_BLOCK, 2 * baseline[id].longest);
    for (const t of texts) {
      if (t.length > limit) out.push(`${where}: a ${t.length}-character block, longer than this page allows (${limit}): "${t.slice(0, 80)}…"`);
      if (PROFILE.test(t)) out.push(`${where}: profile or log notes outside "Notes for your next review": "${t.slice(0, 80)}"`);
    }
  }
  if (notes && !notes.hidden && !report.web) out.push('Settings: "Notes for your next review" shows in a local report; locally they are saved in ~/.second-look');
  if (notes && report.web && notes.text && !/^# Second Look profile|^## \d{4}-\d{2}-\d{2}/m.test(notes.text)) {
    out.push(`Settings: "Notes for your next review" holds something other than the profile and the log: "${notes.text.slice(0, 80)}"`);
  }
  await page.close();
  return {counts, outOfPlace: [...new Set(out)]};
}

// ---------- running it ----------

async function run(files, {quiet = false} = {}) {
  const reports = files.map(readReport);
  // two apps' reports often share a file name (2026-12-08.html): name those by their folder too
  const shared = new Set(reports.map(r => r.name).filter((n, i, all) => all.indexOf(n) !== i));
  for (const r of reports) if (shared.has(r.name)) r.name = path.join(path.basename(path.dirname(r.file)), r.name);
  const browser = await chromium.launch({
    executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true});
  try {
    const baseline = await templateBaseline(browser);
    for (const r of reports) Object.assign(r, await inspectReport(browser, r, baseline));
  } finally {
    await browser.close();
  }
  const pairs = [];
  for (let i = 0; i < reports.length; i++) for (let j = i + 1; j < reports.length; j++) {
    const [a, b] = [reports[i], reports[j]];
    const data = compareData(a, b);
    const judgment = Object.keys(a.counts).filter(k => a.counts[k] !== b.counts[k]).map(k => `${k}: ${a.counts[k]} vs ${b.counts[k]}`);
    pairs.push({a, b, ...data, judgment});
  }
  if (!quiet) print(reports, pairs);
  return {reports, pairs, failed: pairs.some(p => p.mismatch.length) || reports.some(r => r.outOfPlace.length)};
}

function print(reports, pairs) {
  const list = (title, items, cap = 30) => {
    if (!items.length) return;
    console.log(`  ${title} (${items.length})`);
    for (const x of items.slice(0, cap)) console.log(`    ${x}`);
    if (items.length > cap) console.log(`    … and ${items.length - cap} more`);
  };
  console.log('Text out of place');
  for (const r of reports) {
    console.log(`  ${r.outOfPlace.length ? 'FAIL' : 'ok  '}  ${r.name} (${r.app})`);
    for (const x of r.outOfPlace) console.log(`        ${x}`);
  }
  for (const p of pairs) {
    console.log(`\n${p.a.name} (${p.a.app})  vs  ${p.b.name} (${p.b.app})`);
    console.log(`  Compared: ${p.compared.join(', ') || 'no source both reports could read'}`);
    list('Mismatch', p.mismatch);
    list('Different coverage, not compared', p.coverage);
    list('Judgment differences, not counted as mismatches', p.judgment);
    if (!p.mismatch.length) console.log('  No mismatches');
  }
}

function inputs(argv) {
  const files = argv.flatMap(arg => {
    const p = path.resolve(arg.replace(/^~(?=\/)/, os.homedir()));
    if (!fs.existsSync(p)) { console.error(`No file or folder at ${p}`); process.exit(2); }
    return fs.statSync(p).isDirectory()
      ? fs.readdirSync(p).filter(f => f.endsWith('.html')).sort().map(f => path.join(p, f)) : [p];
  });
  if (files.length < 2) { console.error('Give two or more reports, or a folder with two or more.'); process.exit(2); }
  return files;
}

// Built from the same sample history, the scenarios must agree on every number; a doctored copy must not.
async function selfTest() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-compare-'));
  execFileSync(process.execPath, [path.join(here, 'report-scenarios.mjs')], {env: {...process.env, SECOND_LOOK_QA_DIR: dir}});
  const at = name => path.join(dir, name + '.html');

  // a copy with one number changed and profile notes pasted into Settings
  const html = fs.readFileSync(at('full'), 'utf8');
  const cube = constant(html, 'CUBE', 'full');
  const row = cube.find(r => r.days?.some(d => d.sessions > 0));
  const day = row.days.find(d => d.sessions > 0);
  day.corrections += 1; row.corrections += 1;
  const profile = '# Second Look profile\nbuilds: a habit-tracking app for personal and family use\n' + 'role: designer. '.repeat(50);
  const doctored = html
    .replace(/^(\s*const CUBE = ).*;\s*$/m, (_, start) => `${start}${JSON.stringify(cube)};`)
    .replace('<h3 id="coverage-title">Report sources</h3>\n    </div>', m => `${m}\n    <p>${profile}</p>`);
  assert.notEqual(doctored, html, 'the doctored copy changed');
  fs.writeFileSync(at('doctored'), doctored);
  fs.copyFileSync(at('full'), at('full-again'));

  const scenarios = fs.readdirSync(dir).filter(f => f.endsWith('.html') && f !== 'doctored.html').map(f => path.join(dir, f));
  const {reports} = await run(scenarios, {quiet: true});
  for (const r of reports) assert.deepEqual(r.outOfPlace, [], `${r.name} has nothing out of place`);

  const same = (await run([at('full'), at('full-again')], {quiet: true})).pairs[0];
  assert.deepEqual([same.mismatch, same.coverage, same.judgment], [[], [], []], 'a report agrees with its copy');

  const bad = await run([at('full'), at('doctored')], {quiet: true});
  assert.deepEqual(bad.pairs[0].mismatch, [`${SOURCE_NAMES[row.source]} ${day.date} ${row.category}: corrections ${day.corrections - 1} vs ${day.corrections}`]);
  assert.ok(bad.reports[1].outOfPlace.some(x => x.startsWith('Settings: a ')), 'the long block in Settings is caught');
  assert.ok(bad.reports[1].outOfPlace.some(x => x.includes('profile or log notes')), 'the profile notes are caught');
  assert.ok(bad.failed);

  const web = (await run([at('full'), at('claude-ai-sampled')], {quiet: true})).pairs[0];
  assert.deepEqual(web.mismatch, [], 'claude.ai reads nothing the local report reads, so nothing is compared');
  assert.ok(web.coverage.some(x => x.startsWith('Claude Code: logs in the first report, not_readable')));
  assert.ok(web.coverage.some(x => x.startsWith('limits: in the first report only')));

  const judgment = (await run([at('full'), at('no-findings')], {quiet: true})).pairs[0];
  assert.deepEqual(judgment.mismatch, [], 'the same history gives the same numbers');
  assert.ok(judgment.judgment.some(x => x.startsWith('recommendation cards: ')), 'a different card count is a judgment difference');

  fs.rmSync(dir, {recursive: true, force: true});
  console.log(`report-compare self-test passed: ${scenarios.length} scenarios, nothing out of place; a copy agrees; ` +
    'a changed number and pasted profile notes are caught; claude.ai is different coverage; card counts are judgment differences.');
}

const argv = process.argv.slice(2);
if (!argv.length) await selfTest();
else {
  const {failed} = await run(inputs(argv));
  process.exitCode = failed ? 1 : 0;
}
