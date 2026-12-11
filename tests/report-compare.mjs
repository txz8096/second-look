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
import {SOURCE_NAMES, compareData, constant, readReport} from './same-numbers.mjs';

const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
  ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
const here = path.dirname(fileURLToPath(import.meta.url));
const TEMPLATE = path.resolve(here, '../plugins/second-look/skills/second-look/report-template.html');

const PAGE_NAMES = {overview: 'Overview', 'part-2': 'Recommendations', 'part-3': 'Skills', 'part-1': 'Habits & usage', settings: 'Settings'};
// profile and log lines (SKILL.md "Files"): they belong in ~/.second-look, or on claude.ai in "Notes for your next review"
const PROFILE = /^# Second Look profile|^## \d{4}-\d{2}-\d{2} \(covers|^(Run|Snapshot): |\buser profile\b/im;
const MIN_BLOCK = 600; // the longest text block a page allows is twice its longest in the template, and at least this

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
    // .older-end is built by the template's own script on a first review of the most recent sessions, so the sample page never shows it
    const allowed = new Set([...baseline[id].blocks, '.older-end']);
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
