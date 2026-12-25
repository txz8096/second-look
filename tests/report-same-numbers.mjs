// Tests the S3 gate in same-numbers.mjs ("Same evidence, same numbers") on reports built by report-scenarios.mjs:
// two apps whose reports agree pass; a changed number, a changed number label, a report that leaves out a source,
// a missing report or too few shared planted patterns fail and name what differs and between which runs.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {PATTERN_LINE, constant, launchChrome, readLabels, sameNumbersGate, sharedNeeded} from './same-numbers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-same-numbers-'));
execFileSync(process.execPath, [path.join(here, 'report-scenarios.mjs')], {env: {...process.env, SECOND_LOOK_QA_DIR: dir}});
const at = name => path.join(dir, name + '.html');
const full = fs.readFileSync(at('full'), 'utf8');
const write = (name, html) => { assert.notEqual(html, full, `${name} differs from the full report`); fs.writeFileSync(at(name), html); return at(name); };

// copies of the full report: one number changed, one number label changed, one source left out
const cube = constant(full, 'CUBE', 'full');
const row = cube.find(r => r.days?.some(d => d.sessions > 0));
const day = row.days.find(d => d.sessions > 0);
day.sessions += 1; row.sessions = (row.sessions || 0) + 1;
const numberChanged = write('number', full.replace(/^(\s*const CUBE = ).*;\s*$/m, (_, start) => `${start}${JSON.stringify(cube)};`));
const labelChanged = write('label', full.replace('title: "Long-session share"', 'title: "Bloat rate"'));
const scope = constant(full, 'SCOPE', 'full');
const dropped = scope.sources.find(s => s.state === 'not_found') || scope.sources.at(-1);
const sourceLeftOut = write('source', full.replace(/^(\s*const SCOPE = ).*;\s*$/m,
  (_, start) => `${start}${JSON.stringify({...scope, sources: scope.sources.filter(s => s !== dropped)})};`));
fs.copyFileSync(at('full'), at('full-again'));

const NAMES = ['rules', 'restarts', 'links', 'weekly', 'unchecked', 'model', 'skill', 'wording', 'images', 'same-bug', 'existing-rule'];
const planted = n => Object.fromEntries(NAMES.map((p, i) => [p, i < n ? 'found' : 'missed']));
const run = (app, n, report, found = 11, extra = {}) => ({app, run: `r${n}`, report, planted: planted(found), ...extra});

const browser = await launchChrome();
const labelsOf = file => readLabels(browser, file);
const gate = runs => sameNumbersGate(runs, {labelsOf});
try {
  assert.equal(sharedNeeded(11), 8, 'the line is 8 of 11');
  assert.equal(sharedNeeded(2), 2, '--plant weekly,links needs both');
  assert.deepEqual(PATTERN_LINE, {need: 8, of: 11});

  // a match passes
  const same = await gate([run('Claude Code', 1, at('full')), run('Claude Code', 2, at('full')), run('Codex', 1, at('full-again'))]);
  assert.ok(same.judged && same.passed, `the same report from two apps passes: ${same.failures.join('; ')}`);
  assert.deepEqual(same.patterns.map(p => [p.shared.length, p.need, p.total]), [[11, 8, 11]]);

  // a number that differs fails, naming the number and both runs
  const num = await gate([run('Claude Code', 1, at('full')), run('Codex', 1, numberChanged)]);
  assert.equal(num.passed, false);
  assert.deepEqual(num.failures, [`Claude Code r1 vs Codex r1: ${{claude_ai: 'claude.ai', claude_code: 'Claude Code', codex: 'Codex', cursor: 'Grok Build'}[row.source] || row.source} ` +
    `${day.date} ${row.category}: sessions ${day.sessions - 1} vs ${day.sessions}`]);

  // a number label that differs fails
  const label = await gate([run('Claude Code', 1, at('full')), run('Codex', 1, labelChanged)]);
  assert.deepEqual(label.failures.sort(), ['Claude Code r1 vs Codex r1: number label "Bloat rate" 0 vs 2 times',
    'Claude Code r1 vs Codex r1: number label "Long-session share" 2 vs 0 times'].sort());

  // a source one report leaves out fails: that report doesn't say what it covers
  const source = await gate([run('Claude Code', 1, at('full')), run('Codex', 1, sourceLeftOut)]);
  assert.equal(source.passed, false);
  assert.ok(source.failures.some(f => f.includes('listed in the Claude Code report only') && f.includes("doesn't say what it covers")), source.failures.join('; '));

  // a source the apps read differently, and say so, is coverage, not a failure: the claude.ai report can't read logs
  const web = await gate([run('Claude Code', 1, at('full')), run('claude.ai', 1, at('claude-ai-sampled'))]);
  assert.ok(web.coverage.some(c => c.includes('Claude Code: logs in the first report, not_readable')), web.coverage.join('; '));
  // a label can name sessions ("Before · 1,668 sessions"); only a count that differs or a source left out fails here
  assert.ok(!web.failures.some(f => /: sessions \d|corrections \d|listed in/.test(f)), web.failures.join('; '));

  // planted patterns: 8 shared passes, 7 fails and names the ones only one app found
  const eight = await gate([run('Claude Code', 1, at('full'), 11), run('Codex', 1, at('full-again'), 8)]);
  assert.ok(eight.passed, eight.failures.join('; '));
  const seven = await gate([run('Claude Code', 1, at('full'), 11), run('Codex', 1, at('full-again'), 7)]);
  assert.deepEqual(seven.failures, ['planted patterns: Claude Code and Codex share 7 of 11 (rules, restarts, links, weekly, unchecked, model, skill); ' +
    'the line is 8. Only Claude Code: wording, images, same-bug, existing-rule.']);
  // a pattern counts for an app when more than half its runs found it
  const split = await gate([run('Claude Code', 1, at('full')), run('Codex', 1, at('full'), 7), run('Codex', 2, at('full'), 11), run('Codex', 3, at('full'), 8)]);
  assert.equal(split.patterns[0].shared.length, 8, 'rules..wording: 2 or 3 of 3 Codex runs');
  assert.ok(split.passed, split.failures.join('; '));
  // a dry run judges numbers only
  const dry = await gate([run('Claude Code', 1, at('full'), 5, {dryRun: true}), run('Codex', 1, at('full-again'), 5, {dryRun: true})]);
  assert.ok(dry.passed && dry.notes.some(n => n.startsWith('Dry run')));

  // an app with no report fails; one app alone isn't judged
  const none = await gate([run('Claude Code', 1, at('full')), run('Codex', 1, null)]);
  assert.ok(none.failures.includes("Codex: no run left a report, so its numbers can't be compared"));
  const alone = await gate([run('Claude Code', 1, at('full')), run('Claude Code', 2, numberChanged)]);
  assert.equal(alone.judged, false, 'runs of one app are not compared with each other');
} finally {
  await browser.close();
  fs.rmSync(dir, {recursive: true, force: true});
}
console.log('same-numbers gate test passed: a match passes; a changed number, number label or left-out source fails and names ' +
  'the runs; claude.ai coverage is a note; 8 of 11 shared patterns passes and 7 fails; a missing report fails; one app is not judged.');
