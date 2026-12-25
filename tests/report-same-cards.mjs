// Tests the card gate in same-cards.mjs ("Same evidence, same cards", MEL-242) with no model: made-up runs on the
// eval fixture's own truth and answer key. Runs from two apps that keep the same cards pass; a card a script
// decides kept by one run only, or naming different apps, fails and names the card and both runs; model-found cards
// are held to their own line; runs of one app are not judged. Then the eval itself: a dry batch passes and prints
// the section, and the same batch with one run's record changed exits 1.
import assert from 'node:assert/strict';
import {execFileSync, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {CARDS_PROMPT, cardsBrief} from './cards-only.mjs';
import {MODEL_CARD_LINE, againstKey, cardApps, cardsNeeded, keptCards, parseLine, sameCardsGate} from './same-cards.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-same-cards-'));
try {
  // ---------- the answer key ----------
  execFileSync('python3', [path.join(here, 'eval_fixture.py'), path.join(dir, 'home'), '--truth', path.join(dir, 'truth.json')]);
  const truth = JSON.parse(fs.readFileSync(path.join(dir, 'truth.json'), 'utf8'));
  const key = truth.answer_key;
  assert.deepEqual(Object.keys(key.planted).sort(), Object.keys(truth.planted).sort(), 'every planted pattern has an answer');
  assert.deepEqual(Object.keys(key.traps).sort(), Object.keys(truth.traps).sort(), 'every trap has an answer');
  assert.ok(Object.values(key.traps).every(t => t.keep === false), 'every trap is dropped');
  assert.deepEqual(key.planted.skill, {keep: true, card: false}, 'the stale skill is a Skills row, not a card');
  assert.deepEqual(Object.entries(key.planted).filter(([, k]) => k.decided_by === 'script').map(([n, k]) => [n, k.line]),
    [['restarts', 'briefing'], ['unchecked', 'unchecked_ships'], ['model', 'model_mix']]);
  // apps come from the sessions planted: every quick question on the strongest model ran in Claude Code
  assert.ok(truth.planted.model.sessions.every(id => id.startsWith('claude_code:')));
  assert.deepEqual(key.planted.model.apps, ['Claude Code']);
  assert.deepEqual(key.planted.links.apps, ['Claude Code', 'Codex']);
  assert.equal(key.planted.restarts.apps, null, 'the briefing row gives its own apps');

  // ---------- reading a report's cards ----------
  const template = fs.readFileSync(path.join(here, '../plugins/second-look/skills/second-look/report-template.html'), 'utf8');
  const sample = cardApps(template);
  assert.deepEqual(sample['p-model'], ['Claude Code']);
  assert.deepEqual(sample['p-brief'], ['Claude Code', 'Codex', 'Grok Build', 'claude.ai'], 'the "From your last review" pill is not an app');
  assert.equal(Object.keys(sample).length, 8, 'every card in the sample report is read');

  // ---------- made-up runs ----------
  // A right review: one kept candidate per planted pattern, each citing that pattern's sessions and pointing at its
  // own card, plus the retro card. Script-decided ones carry the line select_cards.py printed.
  const areaOf = name => truth.planted[name].areas[0];
  const right = () => {
    const candidates = [], apps = {};
    for (const [name, k] of Object.entries(key.planted)) {
      if (!k.card) continue;
      candidates.push({id: name, area: areaOf(name), pattern: name, reason: '', decision: 'kept', card: `p-${name}`,
        evidence: truth.planted[name].sessions.slice(0, 3), ...(k.line ? {line: k.line} : {})});
      apps[`p-${name}`] = k.apps || ['Claude Code', 'Codex'];
    }
    candidates.push({id: 'retro', area: 'retro', pattern: 'Two projects passed the retro line.', reason: '', decision: 'kept', card: 'p-retro', evidence: ['retro.candidates']});
    apps['p-retro'] = ['Claude Code'];
    for (const [name, sessions] of Object.entries(truth.traps)) {
      candidates.push({id: `trap-${name}`, area: 'corrections', pattern: `considered ${name}`, reason: 'under the line', decision: 'dropped', evidence: sessions.slice(0, 2)});
    }
    return {candidates, apps};
  };
  const run = (app, n, change = () => {}, extra = {}) => {
    const r = right();
    change(r);
    return {app, run: `r${n}`, cards: keptCards({candidates: r.candidates}, truth, r.apps), ...extra};
  };
  const drop = name => r => { r.candidates.find(c => c.id === name).decision = 'dropped'; };
  const gate = (runs, options) => sameCardsGate(runs, truth, options);

  // a right review reads as the answer key
  const cards = run('Claude Code', 1).cards;
  assert.deepEqual(cards.filter(c => c.kind === 'script').map(c => c.key).sort(), ['briefing', 'model_mix', 'retro', 'unchecked_ships']);
  assert.deepEqual(cards.filter(c => c.kind === 'model').map(c => c.key).sort(), ['existing-rule', 'images', 'links', 'rules', 'same-bug', 'weekly', 'wording']);
  assert.deepEqual(againstKey(cards, truth), []);

  // runs that agree pass
  const agree = gate([run('Claude Code', 1), run('Claude Code', 2), run('Codex', 1)]);
  assert.ok(agree.judged && agree.passed, agree.failures.join('; '));
  // 7 model-found patterns and 7 traps on the key; 14 of 14, and the line is 10 of 11 of them, rounded up
  assert.deepEqual(agree.pairs.map(p => [p.runs.join(' vs '), p.script, p.agree, p.total, p.need]),
    [['Claude Code r1 vs Codex r1', 4, 14, 14, 13], ['Claude Code r2 vs Codex r1', 4, 14, 14, 13]]);
  assert.deepEqual(agree.key, []);
  assert.deepEqual(MODEL_CARD_LINE, {need: 10, of: 11});
  assert.equal(cardsNeeded(11), 10);

  // a card a script decides, kept by one run only: fails, naming the card and both runs
  const kept = gate([run('Claude Code', 1), run('Codex', 1, drop('model'))]);
  assert.deepEqual(kept.failures, ['Claude Code r1 vs Codex r1: the model_mix card (planted pattern "model"), which a script decides, is kept by Claude Code r1 only']);
  assert.deepEqual(kept.key, ['Codex r1: didn\'t keep planted pattern "model"']);
  // the retro card is a script's too, and so is a kept candidate in a script's area with no line
  const retro = gate([run('Claude Code', 1, drop('retro')), run('Codex', 1)]);
  assert.deepEqual(retro.failures, ['Claude Code r1 vs Codex r1: the retro card, which a script decides, is kept by Codex r1 only']);
  const delegation = gate([run('Claude Code', 1), run('Codex', 1, r => {
    r.candidates.push({id: 'helper', area: 'delegation', pattern: 'Lookups crowd long sessions.', reason: '', decision: 'kept', card: 'p-helper', evidence: ['delegation']});
    r.apps['p-helper'] = ['Codex'];
  })]);
  assert.deepEqual(delegation.failures, ['Claude Code r1 vs Codex r1: a delegation card with no line, which a script decides, is kept by Codex r1 only']);

  // the same card with different apps: fails, naming the card, the apps and both runs
  const apps = gate([run('Claude Code', 1), run('Codex', 1, r => { r.apps['p-unchecked'] = ['Claude Code']; })]);
  assert.deepEqual(apps.failures, ['Claude Code r1 vs Codex r1: the unchecked_ships card (planted pattern "unchecked") names Claude Code, Codex in Claude Code r1 and Claude Code in Codex r1']);
  assert.deepEqual(apps.key, ['Codex r1: "unchecked" names Claude Code; the key says Claude Code, Codex']);
  // a kept candidate with no card in the report names no apps, which is a difference too
  const noCard = gate([run('Claude Code', 1), run('Codex', 1, r => { delete r.apps['p-model']; })]);
  assert.deepEqual(noCard.failures, ['Claude Code r1 vs Codex r1: the model_mix card (planted pattern "model") names Claude Code in Claude Code r1 and no card in its report in Codex r1']);

  // model-found cards have their own line: 1 difference of 14 passes and is listed, 2 fail, whether a card is
  // kept by one run only or names different apps
  const inside = gate([run('Claude Code', 1), run('Codex', 1, r => { r.apps['p-links'] = ['Codex']; })]);
  assert.ok(inside.passed, inside.failures.join('; '));
  assert.deepEqual([inside.pairs[0].agree, inside.pairs[0].total, inside.pairs[0].need], [13, 14, 13]);
  assert.deepEqual(inside.pairs[0].differ, ['planted pattern "links" names Claude Code, Codex in Claude Code r1 and Codex in Codex r1']);
  const two = gate([run('Claude Code', 1), run('Codex', 1, r => { drop('images')(r); r.apps['p-links'] = ['Codex']; })]);
  assert.match(two.failures[0], /^Claude Code r1 vs Codex r1: model-found cards: the runs agree on 12 of 14; the line is 13\. /);
  // at the first line, 8 of 11, three differences passed
  assert.ok(gate([run('Claude Code', 1), run('Codex', 1, r => { drop('images')(r); drop('wording')(r); r.apps['p-links'] = ['Codex']; })], {line: parseLine('8/11')}).passed);
  const four = r => { drop('images')(r); drop('wording')(r); drop('weekly')(r); drop('same-bug')(r); };
  const outside = gate([run('Claude Code', 1), run('Codex', 1, four)]);
  assert.equal(outside.failures.length, 1);
  assert.match(outside.failures[0], /^Claude Code r1 vs Codex r1: model-found cards: the runs agree on 10 of 14; the line is 13\. /);
  assert.match(outside.failures[0], /planted pattern "same-bug" is kept by Claude Code r1 only/);
  // the line is configurable: at 11 of 11 one difference fails; a looser line lets the four through
  assert.equal(gate([run('Claude Code', 1), run('Codex', 1, drop('images'))], {line: parseLine('11/11')}).passed, false);
  assert.ok(gate([run('Claude Code', 1), run('Codex', 1, drop('images'))]).passed);
  assert.ok(gate([run('Claude Code', 1), run('Codex', 1, four)], {line: {need: 7, of: 11}}).passed);
  assert.throws(() => parseLine('12/11'));
  assert.throws(() => parseLine('most'));
  // a script-decided card never falls under the looser line
  assert.equal(gate([run('Claude Code', 1), run('Codex', 1, drop('model'))], {line: {need: 1, of: 11}}).passed, false);

  // a trap kept by one run counts against the model-found line and shows against the key
  const trap = r => { const c = r.candidates.find(c => c.id === 'trap-currency'); c.decision = 'kept'; c.card = 'p-currency'; r.apps['p-currency'] = ['Claude Code']; };
  const trapped = gate([run('Claude Code', 1, trap), run('Codex', 1)]);
  assert.ok(trapped.passed);
  assert.deepEqual(trapped.pairs[0].differ, ['trap "currency" is kept by Claude Code r1 only']);
  assert.deepEqual(trapped.key, ['Claude Code r1: kept trap "currency"']);

  // a kept card that matches nothing planted is the same card in two runs when they cite a session in common
  const noise = ['claude_code:aaaa0001', 'claude_code:aaaa0002', 'codex:aaaa0003'];
  const extra = (ids, on = ['Claude Code']) => r => {
    r.candidates.push({id: 'extra', area: 'corrections', pattern: 'Dates get rewritten in the wrong format.', reason: '', decision: 'kept', card: 'p-extra', evidence: ids});
    r.apps['p-extra'] = on;
  };
  const shared = gate([run('Claude Code', 1, extra(noise.slice(0, 2))), run('Codex', 1, extra(noise.slice(1)))]);
  assert.deepEqual([shared.pairs[0].agree, shared.pairs[0].total, shared.pairs[0].differ.length], [15, 15, 0]);
  const apart = gate([run('Claude Code', 1, extra(noise.slice(0, 1))), run('Codex', 1, extra(noise.slice(2), ['Codex']))]);
  assert.deepEqual([apart.pairs[0].agree, apart.pairs[0].total], [14, 16]);
  assert.deepEqual(apart.pairs[0].differ, ['"corrections: Dates get rewritten in the wrong format." (matches nothing planted) is kept by Claude Code r1 only',
    '"corrections: Dates get rewritten in the wrong format." (matches nothing planted) is kept by Codex r1 only']);

  // every pair of runs from different apps is judged, and never two runs of one app
  const pairs = gate([run('Claude Code', 1), run('Claude Code', 2, drop('model')), run('Codex', 1), run('Codex', 2)]);
  assert.deepEqual(pairs.failures.map(f => f.split(':')[0]), ['Claude Code r2 vs Codex r1', 'Claude Code r2 vs Codex r2']);
  const alone = gate([run('Claude Code', 1), run('Claude Code', 2, drop('model'))]);
  assert.equal(alone.judged, false, 'runs of one app are not compared with each other');
  assert.deepEqual(alone.failures, []);

  // a run with no candidate record fails; a batch from before the answer key still sorts cards by area
  const none = gate([run('Claude Code', 1), {app: 'Codex', run: 'r1', cards: null}]);
  assert.deepEqual(none.failures, ["Codex r1: no candidate record, so its cards can't be compared"]);
  const older = Object.fromEntries(Object.entries(truth).filter(([name]) => name !== 'answer_key'));
  const old = (app, change = () => {}) => { const r = right(); change(r); return {app, run: 'r1', cards: keptCards({candidates: r.candidates}, older, r.apps)}; };
  const before = sameCardsGate([old('Claude Code'), old('Codex', drop('model'))], older);
  assert.equal(before.failures.length, 1);
  assert.match(before.failures[0], /model_mix card.*which a script decides, is kept by Claude Code r1 only/);
  assert.deepEqual([before.pairs[0].agree, before.pairs[0].total], [14, 14]);

  // ---------- the eval runs the gate ----------
  const evalScript = path.join(here, 'cross-platform-eval.mjs'), batch = path.join(dir, 'batch');
  const dry = spawnSync(process.execPath, [evalScript, '--dry-run', '--smoke', '--out', batch], {encoding: 'utf8'});
  assert.equal(dry.status, 0, dry.stdout + dry.stderr);
  assert.match(dry.stdout, /Same evidence, same cards: pass across Claude Code, Codex\./);
  const summary = () => fs.readFileSync(path.join(batch, 'summary.md'), 'utf8');
  assert.match(summary(), /## Same evidence, same cards \(MEL-242\)\n\n\*\*Pass\*\* across Claude Code, Codex\./);
  assert.match(summary(), /at least 10 of 11, the line the author set/);
  // one app's record drops the card the numbers keep: the batch exits 1 and names the card and the two runs
  const reports = path.join(batch, 'runs/codex-default-r1/home/.second-look/reports');
  const file = path.join(reports, fs.readdirSync(reports).find(f => f.endsWith('.candidates.json')));
  const record = JSON.parse(fs.readFileSync(file, 'utf8'));
  record.candidates.find(c => c.line === 'model_mix').decision = 'dropped';
  fs.writeFileSync(file, JSON.stringify(record));
  const scored = spawnSync(process.execPath, [evalScript, '--score', batch], {encoding: 'utf8'});
  assert.equal(scored.status, 1, scored.stdout + scored.stderr);
  const failure = 'Claude Code claude-sonnet-r1 vs Codex codex-default-r1: the model_mix card (planted pattern "model"), which a script decides, is kept by Claude Code claude-sonnet-r1 only';
  assert.ok(scored.stderr.includes('Same evidence, same cards: FAIL across Claude Code, Codex (1):') && scored.stderr.includes(failure), scored.stderr);
  assert.match(scored.stdout, /S3 same evidence, same numbers: pass/, 'the number gate is judged apart');
  assert.ok(summary().includes('**Fail** across Claude Code, Codex.') && summary().includes(`- ${failure}`));

  // ---------- cards-only mode: one step of a review, for an app whose quota can't pay for a whole one ----------
  const skillMd = fs.readFileSync(path.join(here, '../plugins/second-look/skills/second-look/SKILL.md'), 'utf8');
  const brief = cardsBrief(skillMd);
  for (const part of ['## 2. Habit evidence', '### What they keep correcting', '## Saving time and usage', '## 3. Repeat work',
    '### Suggested routines', '### Goals worth retrying on a new model', '## Cards the numbers decide', '## The candidate record', '## Choosing the cards', '**Only cards that hold up.**', '"decision": "kept | dropped"']) {
    assert.ok(brief.includes(part), `the brief holds ${part}`);
  }
  for (const left of ['## Project retro', '## 4. The report', '**Keep your skills current**']) assert.ok(!brief.includes(left), `the brief leaves out ${left}`);
  assert.ok(brief.length < skillMd.length / 3, `the brief is under a third of SKILL.md (${brief.length} of ${skillMd.length} characters)`);
  assert.throws(() => cardsBrief(skillMd.replace('## Cards the numbers decide', '## Cards')), /no "## Cards the numbers decide" section/);
  // every run gets the same files, made once; a right record passes and no report is built
  const only = path.join(dir, 'cards-only');
  const first = spawnSync(process.execPath, [evalScript, '--cards-only', '--dry-run', '--smoke', '--out', only], {encoding: 'utf8'});
  assert.equal(first.status, 0, first.stdout + first.stderr);
  assert.match(first.stdout, /S3 same evidence, same numbers: not judged\. Cards only/);
  assert.match(first.stdout, /Same evidence, same cards: pass across Claude Code, Codex\./);
  const runDir = name => path.join(only, 'runs', name);
  for (const name of ['evidence.json', 'history.json', 'rows.json', 'routines.txt', 'brief.md']) {
    const shared = fs.readFileSync(path.join(only, 'shared', name));
    for (const r of ['claude-sonnet-r1', 'codex-default-r1']) assert.ok(shared.equals(fs.readFileSync(path.join(runDir(r), name))), `${r} got the batch's ${name}`);
  }
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(only, 'shared/rows.json'), 'utf8')).cards.map(r => r.line).sort(),
    ['briefing', 'helper_agent', 'long_sessions', 'model_mix', 'output_checks', 'unchecked_ships']);
  assert.deepEqual(fs.readdirSync(path.join(runDir('codex-default-r1'), 'home/.second-look/reports')), [], 'no report is built');
  assert.match(CARDS_PROMPT('/x'), /Read brief\.md first/);
  // the routines list is whole: every request of the planted Monday summary is in it
  const routines = fs.readFileSync(path.join(only, 'shared/routines.txt'), 'utf8');
  for (const id of truth.planted.weekly.sessions) assert.ok(routines.includes(id), `routines.txt lists ${id}`);
  // one app names another app on a card the script decides, and drops a model-found one: the first fails the batch
  const cardsFile = path.join(runDir('codex-default-r1'), 'cards.json');
  const written = JSON.parse(fs.readFileSync(cardsFile, 'utf8'));
  written.candidates.find(c => c.line === 'model_mix').apps = ['Claude Code', 'Codex'];
  written.candidates.find(c => c.id === 'images').decision = 'dropped';
  fs.writeFileSync(cardsFile, JSON.stringify(written));
  const again = spawnSync(process.execPath, [evalScript, '--score', only], {encoding: 'utf8'});
  assert.equal(again.status, 1, again.stdout + again.stderr);
  assert.ok(again.stderr.includes('the model_mix card (planted pattern "model") names Claude Code in Claude Code claude-sonnet-r1 and Claude Code, Codex in Codex codex-default-r1'), again.stderr);
  const onlySummary = fs.readFileSync(path.join(only, 'summary.md'), 'utf8');
  assert.ok(onlySummary.includes('**Cards only**') && onlySummary.includes('planted pattern "images" is kept by Claude Code claude-sonnet-r1 only'));
  // an app with no command line: --manual sets up the same files and prints the prompt; --score picks up its cards.json
  const byHand = spawnSync(process.execPath, [evalScript, '--manual', 'cursor:default', '--out', only], {encoding: 'utf8'});
  assert.equal(byHand.status, 0, byHand.stdout + byHand.stderr);
  const handDir = runDir('cursor-default-r1');
  assert.ok(byHand.stdout.includes('Open Grok Build (Cursor)') && byHand.stdout.includes('Read brief.md first') && byHand.stdout.includes('When cards.json is saved'), byHand.stdout);
  assert.ok(fs.readFileSync(path.join(only, 'shared/brief.md')).equals(fs.readFileSync(path.join(handDir, 'brief.md'))), "the manual run got the batch's brief");
  assert.equal(fs.readFileSync(path.join(handDir, 'prompt.txt'), 'utf8'), CARDS_PROMPT(fs.realpathSync(handDir)));
  const waiting = spawnSync(process.execPath, [evalScript, '--score', only], {encoding: 'utf8'});
  assert.ok(!waiting.stderr.includes('Grok Build'), 'a manual run with no cards.json yet is not scored');
  fs.copyFileSync(path.join(runDir('claude-sonnet-r1'), 'cards.json'), path.join(handDir, 'cards.json'));
  const picked = spawnSync(process.execPath, [evalScript, '--score', only], {encoding: 'utf8'});
  assert.ok(fs.readFileSync(path.join(only, 'summary.md'), 'utf8').includes('| Claude Code claude-sonnet-r1 vs Grok Build (Cursor) cursor-default-r1 | 3 | 14 of 14 | 13 |'), picked.stdout + picked.stderr);
  // a run that wrote no cards.json has no cards to compare
  fs.rmSync(cardsFile);
  const missing = spawnSync(process.execPath, [evalScript, '--score', only], {encoding: 'utf8'});
  assert.ok(missing.status === 1 && missing.stderr.includes("Codex codex-default-r1: no candidate record, so its cards can't be compared"), missing.stderr);
} finally {
  fs.rmSync(dir, {recursive: true, force: true});
}
console.log('same-cards gate test passed: runs that agree pass; a script-decided card kept by one run only, or naming different apps, ' +
  'fails and names the card and the runs; model-found cards pass at their line and fail under it; one app is not judged; ' +
  'the eval prints the section on a dry run and exits 1 when two apps keep different cards; cards-only runs share one collector output and are held to the same gate.');
