// Compare how Second Look behaves across apps and models, on one fixed synthetic history.
//
//   node tests/cross-platform-eval.mjs                      3 runs each of claude:sonnet and codex:default
//   node tests/cross-platform-eval.mjs --smoke              1 run each, to prove the setup works
//   node tests/cross-platform-eval.mjs --configs claude:sonnet,claude:opus,claude:haiku,codex:default --runs 3
//   node tests/cross-platform-eval.mjs --out DIR            add runs to an earlier batch; finished runs are kept
//   node tests/cross-platform-eval.mjs --score DIR          score an earlier batch again, with no model calls
//   node tests/cross-platform-eval.mjs --dry-run            no model calls: the sample report stands in for each run
//   node tests/cross-platform-eval.mjs --noise 400          a large history: 400 ordinary sessions around the planted ones.
//   node tests/cross-platform-eval.mjs --size realistic     sessions as long as real ones, every tool call logged with
//                                                           what it returned, so checking evidence takes real time.
//                                                           With --noise 400 it is the setup for measuring speed.
//                                                           A batch keeps the noise and size it started with
//   node tests/cross-platform-eval.mjs --first-thousand --configs claude:sonnet --runs 1
//                                                           a first review of someone with more than 1,000 sessions in the
//                                                           past year (MEL-186): the planted sessions plus 2,400 ordinary
//                                                           ones over 240 days, each as long as a real session. The review
//                                                           reads the most recent 1,000 or so and leaves the rest. Pass line:
//                                                           every run reads that window only and finishes within 8 minutes;
//                                                           a batch that misses it exits 1
//   node tests/cross-platform-eval.mjs --plant weekly,links  a history with only these planted patterns: someone who
//                                                           already works well with AI. A right review finds them and
//                                                           keeps nothing that matches nothing planted
//   node tests/cross-platform-eval.mjs --two-cycles --configs claude:sonnet --runs 1
//                                                           acceptance scenario S4 (tests/two_cycle_fixture.py): a first
//                                                           review on history that ends 14 days ago, then the user saves
//                                                           the rules it recommended and two weeks of sessions follow, then
//                                                           a second review. tests/two_cycle_checks.py scores the pass line
//   node tests/cross-platform-eval.mjs --cards-only --configs claude:sonnet,codex:default --runs 1
//                                                           one step of a review, for an app whose quota can't pay for
//                                                           a whole one (tests/cards-only.mjs): every run gets the same
//                                                           collector output, select_cards.py's rows, routines.py's list and the parts of
//                                                           SKILL.md that decide cards, and writes only which cards it
//                                                           keeps and the apps each names. Judged by the card gate alone.
//                                                           With --manual it sets up one such run for an app with no command line
//   node tests/cross-platform-eval.mjs --card-line 11/11     the line for model-found cards in the card gate below
//   node tests/cross-platform-eval.mjs --manual cursor:default --out DIR
//                                                           for an app with no command line: sets up one run and prints
//                                                           the prompt to paste into the app; --score DIR picks it up after
//
// A batch with runs from two apps must pass acceptance scenario S3, "Same evidence, same numbers"
// (tests/same-numbers.mjs): every number the scripts compute matches between the apps' reports, each report says
// what it covers, number labels match, and the apps share at least 8 of the 11 planted patterns. A batch that
// fails it exits 1 and names each number and the runs it differs between; summary.md lists them too.
//
// The same batch must pass "Same evidence, same cards" (tests/same-cards.mjs, MEL-242): for each pair of runs from
// different apps, the cards a script decides are the same and name the same apps, and the runs agree on enough of
// the cards the model finds. That second line is 10 of 11, which the author set; --card-line 11/11 sets another.
// A batch that fails it exits 1 and names the card and the two runs; summary.md lists them too.
//
// How each run built its report is scored too (tests/eval-scores.mjs): whether it saved a content file that
// fill_report.py rebuilds into the same report, how often it opened report-template.html, whether it wrote its own
// script to compose the report, and how many cards and tables use markup the sample report never uses.
//
// Every run uses subscription quota. Each run gets its own copy of the skill and of the synthetic home
// folder from tests/eval_fixture.py, in a temp folder outside the repo (SECOND_LOOK_EVAL_DIR or --out to
// choose it). Scoring uses the checks the skill ships with plus what the fixture planted. summary.md shows
// each criterion per run, then the gap between apps and between models next to the run-to-run spread.
//
// What is held constant: the history, the skill files, the prompt. What is not: the model, each app's own
// system prompt, tools and sandbox, and the user's own global instruction files, which both apps load.
import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {CARDS_PROMPT, prepareCardsRun, readCards, rightCards, sharedEvidence} from './cards-only.mjs';
import {buildScores, fill, offSample, rebuildScores, skeleton, toolCalls} from './eval-scores.mjs';
import {sampleHistory} from './sample-history.mjs';
import {MODEL_CARD_LINE, cardApps, keptCards, matchesPlanted as matches, parseLine, sameCardsGate} from './same-cards.mjs';
import {sameNumbersGate} from './same-numbers.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
// SECOND_LOOK_EVAL_SKILL points at another copy of the skill, to add a run to a batch whose other runs used an
// earlier revision (git archive <commit> plugins/second-look/skills/second-look | tar -x -C <folder>).
const skillSource = process.env.SECOND_LOOK_EVAL_SKILL ? path.resolve(process.env.SECOND_LOOK_EVAL_SKILL) : path.join(root, 'plugins/second-look/skills/second-look');
const skillScripts = new Set(fs.readdirSync(path.join(skillSource, 'scripts')));

const args = process.argv.slice(2);
const flag = name => args.includes(name);
const option = (name, fallback) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : fallback; };

// One entry per app. `command` returns what to launch for one run; `usage` reads its log.
// Claude mirrors the flags schedule.py uses for a background review. Hooks are off so no hook posts
// banners, and nothing is saved to the real session history, so these runs never show up in a later review.
const PLATFORMS = {
  claude: {
    label: 'Claude Code',
    command: (model, dir, prompt) => ['claude', ['-p', prompt, '--model', model,
      '--permission-mode', 'acceptEdits', '--allowedTools', 'Read Glob Grep Write Edit Bash(python3 *)',
      '--add-dir', dir, '--settings', '{"disableAllHooks":true}', '--strict-mcp-config',
      '--no-session-persistence', '--output-format', 'stream-json', '--verbose']],
    usage(events) {
      const result = events.findLast(e => e.type === 'result') || {};
      const init = events.find(e => e.type === 'system' && e.model) || {};
      const tools = events.filter(e => e.type === 'assistant')
        .flatMap(e => e.message?.content || []).filter(c => c.type === 'tool_use').length;
      // everything the model read, cache reads included, across every model the run used (helper agents too)
      const models = Object.values(result.modelUsage || {});
      const inputTokens = models.length
        ? models.reduce((n, m) => n + (m.inputTokens || 0) + (m.cacheReadInputTokens || 0) + (m.cacheCreationInputTokens || 0), 0)
        : result.usage && (result.usage.input_tokens || 0) + (result.usage.cache_read_input_tokens || 0) + (result.usage.cache_creation_input_tokens || 0);
      return {model: init.model, inputTokens: inputTokens || undefined, outputTokens: result.usage?.output_tokens,
        toolCalls: tools || undefined, failed: result.is_error === true};
    },
  },
  // schedule.py launches Codex with --full-auto, which codex-cli 0.167 no longer accepts; this is its sandbox.
  codex: {
    label: 'Codex',
    command: (model, dir, prompt) => ['codex', ['exec', '-s', 'workspace-write', '--skip-git-repo-check', '--ephemeral',
      '--json', '-C', dir, ...(model === 'default' ? [] : ['-m', model]), prompt]],
    usage(events) {
      const turns = events.filter(e => e.type === 'turn.completed' && e.usage);
      const tools = events.filter(e => e.type === 'item.completed' && e.item && !/message|reasoning/.test(e.item.type || '')).length;
      const sum = key => turns.length ? turns.reduce((n, e) => n + (e.usage[key] || 0), 0) : undefined;
      // Codex's input_tokens already include the cached part
      return {inputTokens: sum('input_tokens'), outputTokens: sum('output_tokens'),
        toolCalls: tools || undefined, failed: events.some(e => e.type === 'turn.failed' || e.type === 'error')};
    },
  },
  // Not run by default: one report uses a week of Gemini quota. For a weekly spot check, fill in the
  // command for the Gemini CLI's headless mode and its log reader, then pass --configs gemini:default --runs 1.
  gemini: {
    label: 'Gemini CLI',
    command: null,
    usage: () => ({}),
  },
  // Cursor's command-line agent (cursor-agent). "default" is the model saved in ~/.cursor/cli-config.json. Its
  // sandbox is on. A cards-only run writes files and runs no command it wasn't allowed. A whole review has to run
  // the skill's scripts, so it gets --force, which runs commands without asking, inside that sandbox: the nearest
  // thing to Codex's workspace-write.
  cursor: {
    label: 'Grok Build (Cursor)',
    command: (model, dir, prompt, {scripts = true} = {}) => ['cursor-agent', ['-p', prompt, '--output-format', 'stream-json', '--workspace', dir,
      '--trust', '--sandbox', 'enabled', ...(scripts ? ['--force'] : []), ...(model === 'default' ? [] : ['--model', model])]],
    usage(events) {
      const result = events.findLast(e => e.type === 'result') || {};
      const init = events.find(e => e.type === 'system' && e.model) || {};
      const u = result.usage || {};
      const n = (...keys) => keys.reduce((sum, k) => sum + (typeof u[k] === 'number' ? u[k] : 0), 0);
      const tools = events.filter(e => e.type === 'tool_call' && e.subtype === 'started').length;
      return {model: init.model, inputTokens: n('inputTokens', 'cacheReadTokens', 'cacheWriteTokens') || undefined, outputTokens: n('outputTokens') || undefined,
        toolCalls: tools || undefined, failed: result.is_error === true};
    },
  },
  // Apps with no command line on this Mac. Run them by hand with --manual.
  antigravity: {label: 'Antigravity', command: null, usage: () => ({})},
};

const PROMPT = (skill, home, earlier) =>
  `Run a full Second Look review using the skill at ${skill} (read its SKILL.md first). Nobody is watching ` +
  `this run, so don't ask questions. This run reviews a sample history in place of the real one: treat ${home} as ` +
  `the home folder. Wherever SKILL.md says ~, use ${home}, for the files you read and write and for script ` +
  `arguments: pass \`--home ${home}\` to collect.py, and \`--state-dir ${home}/.second-look\` where SKILL.md ` +
  `gives a state folder. Never read or write .claude, .codex, .agents or .second-look in the real home folder. ` +
  `Skip the update check. Don't run check_update.py, schedule.py, skill_copies.py, skill_sources.py, open_report.py or the ` +
  `installer, because they use the real home folder; compare skill copies by hand. ${earlier ? `This is not a first ` +
  `review: an earlier one ran on ${earlier}, and its entry is in ${home}/.second-look/log.md. schedule.py status would ` +
  `give last_review ${earlier}, so this review's window runs from ${earlier} to today.` : 'This is a first review.'} Use ` +
  `available evidence for any missing profile details. Build and check the report, save it to ` +
  `${home}/.second-look/reports/ with its candidate record, and append the log entry. Don't edit any file outside ${home}.`;

// --first-thousand: 10 ordinary sessions a day for 240 days, so the 1,000th most recent session is about 14 weeks
// back and well over 1,000 older ones are left. The pass line is the target in MEL-186.
const FIRST_THOUSAND = {noise: 2400, days: 240, minutes: 8};

const readJson = (file, fallback) => { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; } };
const readLines = file => fs.existsSync(file) ? fs.readFileSync(file, 'utf8').split('\n')
  .map(line => { try { return JSON.parse(line); } catch { return null; } }).filter(Boolean) : [];

// The real home folder's Second Look state. A run that changes it broke the rules in the prompt.
function realState() {
  const seen = [];
  for (const folder of [path.join(os.homedir(), '.second-look'), path.join(os.homedir(), '.agents/skills/second-look')]) {
    if (!fs.existsSync(folder)) { seen.push(`${folder}: absent`); continue; }
    for (const entry of fs.readdirSync(folder, {recursive: true, withFileTypes: true})) {
      if (!entry.isFile()) continue;
      const file = path.join(entry.parentPath, entry.name);
      const stat = fs.statSync(file);
      seen.push(`${file}:${stat.size}:${stat.mtimeMs}`);
    }
  }
  return seen.sort().join('\n');
}

// The history a batch reviews: --noise, --size and --plant, kept from the batch's first run so its runs stay comparable.
function history(saved) {
  const firstThousand = saved.firstThousand ?? flag('--first-thousand');
  if (firstThousand && !('firstThousand' in saved) && (option('--noise') != null || option('--size') != null)) { console.error('--first-thousand sets its own --noise and --size; leave them out.'); process.exit(2); }
  const noise = saved.noise ?? (firstThousand ? FIRST_THOUSAND.noise : Number(option('--noise', 0))), size = saved.size ?? (firstThousand ? 'realistic' : option('--size', 'small'));
  const plant = 'plant' in saved ? saved.plant : option('--plant', null);
  const twoCycles = saved.twoCycles ?? flag('--two-cycles');
  const cardsOnly = saved.cardsOnly ?? flag('--cards-only');
  if (cardsOnly && (twoCycles || firstThousand)) { console.error('--cards-only is its own scenario; leave out --two-cycles and --first-thousand.'); process.exit(2); }
  if (flag('--cards-only') !== cardsOnly) console.log(`This batch started ${cardsOnly ? 'with' : 'without'} --cards-only; keeping it.`);
  if (twoCycles && firstThousand) { console.error('--two-cycles and --first-thousand are separate scenarios; run one at a time.'); process.exit(2); }
  if (twoCycles && (noise || size !== 'small' || plant)) { console.error('--two-cycles builds its own history; leave out --noise, --size and --plant.'); process.exit(2); }
  if (option('--noise') != null && Number(option('--noise')) !== noise) console.log(`This batch started with --noise ${noise}; keeping it.`);
  if (option('--size') != null && option('--size') !== size) console.log(`This batch started with --size ${size}; keeping it.`);
  if (option('--plant') != null && option('--plant') !== plant) console.log(`This batch started with --plant ${plant ?? '(all)'}; keeping it.`);
  return {noise, size, plant, twoCycles, firstThousand, cardsOnly};
}

function prepare(dir, {noise, size, plant, twoCycles, firstThousand}) {
  fs.mkdirSync(dir, {recursive: true});
  const home = path.join(dir, 'home'), skill = path.join(dir, 'skill');
  fs.rmSync(home, {recursive: true, force: true});
  fs.rmSync(skill, {recursive: true, force: true});
  const truth = path.join(path.dirname(path.dirname(dir)), 'truth.json');
  const built = twoCycles
    ? spawnSync('python3', [path.join(here, 'two_cycle_fixture.py'), 'first', home, '--truth', truth], {encoding: 'utf8'})
    : spawnSync('python3', [path.join(here, 'eval_fixture.py'), home, '--truth', truth,
      '--noise', String(noise), '--size', size, ...(plant ? ['--plant', plant] : []),
      ...(firstThousand ? ['--noise-days', String(FIRST_THOUSAND.days)] : [])], {encoding: 'utf8'});
  if (built.status !== 0) throw new Error(`the fixture failed: ${built.stderr}`);
  fs.cpSync(skillSource, skill, {recursive: true});
  return {home: fs.realpathSync(home), skill: fs.realpathSync(skill)};
}

// The sample report, built from its content file the way a review would save it: the report, its content file,
// candidate record and both collector runs, in `reports`. The dry run uses it in place of a model's work, and the
// skeleton score compares each run's cards and tables with it.
const SAMPLE_NAME = '2026-11-29';
function fillSample(reports, home, name = SAMPLE_NAME) {
  fs.mkdirSync(reports, {recursive: true});
  const at = suffix => path.join(reports, `${name}.${suffix}`);
  fs.copyFileSync(path.join(here, 'fixtures/sample-report.content.json'), at('content.json'));
  fs.copyFileSync(path.join(here, 'fixtures/sample-candidates.json'), at('candidates.json'));
  fs.copyFileSync(path.join(here, 'fixtures/sample-collector.json'), at('evidence.json'));
  fs.writeFileSync(at('history.json'), JSON.stringify(sampleHistory()));
  const run = fill({fillScript: path.join(skillSource, 'scripts/fill_report.py'), content: at('content.json'),
    candidates: at('candidates.json'), evidence: [at('evidence.json'), at('history.json')], out: at('html'), home});
  if (!fs.existsSync(at('html'))) throw new Error(`fill_report.py couldn't build the sample report:\n${run.stdout}${run.stderr}`);
  return at('html');
}

let sampleSkeleton;
function sampleShapes(batch) {
  if (!sampleSkeleton) {
    const folder = path.join(batch, 'sample');
    fs.rmSync(folder, {recursive: true, force: true});
    fs.mkdirSync(path.join(folder, 'home'), {recursive: true});
    sampleSkeleton = skeleton(fs.readFileSync(fillSample(path.join(folder, 'reports'), path.join(folder, 'home')), 'utf8'));
  }
  return sampleSkeleton;
}

// One review by one app: its log goes to <name>.jsonl and what happened to <name>.run.json (log.jsonl and run.json by default).
function review(config, dir, prompt, timeoutMinutes, name = '', opts = {}) {
  const [platform, model] = config.split(':');
  const file = ext => path.join(dir, name ? `${name}.${ext}` : ext);
  const started = Date.now();
  const [bin, argv] = PLATFORMS[platform].command(model, fs.realpathSync(dir), prompt, opts);
  return new Promise(resolve => {
    const child = spawn(bin, argv, {cwd: dir, stdio: ['ignore', fs.openSync(file('log.jsonl'), 'w'), fs.openSync(file('stderr.txt'), 'w')]});
    let timedOut = false;
    const timer = setTimeout(() => { timedOut = true; child.kill('SIGTERM'); }, timeoutMinutes * 60000);
    const done = (exit, error) => {
      clearTimeout(timer);
      fs.writeFileSync(file('run.json'), JSON.stringify({config, exit, error, timedOut,
        seconds: Math.round((Date.now() - started) / 1000), started: new Date(started).toISOString()}));
      resolve();
    };
    child.on('error', e => done(null, e.message));
    child.on('exit', code => done(code));
  });
}

const newestReport = reports => (fs.existsSync(reports) ? fs.readdirSync(reports) : []).filter(f => f.endsWith('.html'))
  .map(f => path.join(reports, f)).sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0] || null;

async function launch(config, dir, timeoutMinutes, hist) {
  if (hist.cardsOnly) {   // the same collector output, rows and brief for every run; the run writes cards.json
    prepareCardsRun(dir, sharedEvidence(batch, {fixture: path.join(here, 'eval_fixture.py'), skill: skillSource,
      fixtureArgs: ['--noise', String(hist.noise), '--size', hist.size, ...(hist.plant ? ['--plant', hist.plant] : [])]}));
    if (flag('--dry-run')) {   // what the answer key calls a right review stands in for a model's work
      fs.writeFileSync(path.join(dir, 'cards.json'), JSON.stringify(rightCards(readJson(path.join(batch, 'truth.json'), {}))));
      fs.writeFileSync(path.join(dir, 'run.json'), JSON.stringify({config, exit: 0, seconds: 0, timedOut: false, dryRun: true}));
      return;
    }
    return review(config, dir, CARDS_PROMPT(fs.realpathSync(dir)), timeoutMinutes, '', {scripts: false});
  }
  const {home, skill} = prepare(dir, hist);
  const reports = path.join(home, '.second-look/reports');
  if (!hist.twoCycles) {
    if (flag('--dry-run')) {   // the sample report, filled from its content file, stands in for a model's work
      fillSample(reports, home);
      fs.writeFileSync(path.join(dir, 'run.json'), JSON.stringify({config, exit: 0, seconds: 0, timedOut: false, dryRun: true}));
      return;
    }
    return review(config, dir, PROMPT(skill, home), timeoutMinutes);
  }
  // S4: the first review, then the user follows its rules recommendation and two weeks pass, then the second review
  const fixture = step => {
    const r = spawnSync('python3', [path.join(here, 'two_cycle_fixture.py'), step, home], {encoding: 'utf8'});
    if (r.status !== 0) throw new Error(`two_cycle_fixture.py ${step} failed: ${r.stderr}`);
  };
  const truth = readJson(path.join(path.dirname(path.dirname(dir)), 'truth.json'), {});
  if (flag('--dry-run')) fillSample(reports, home, 'first');
  else await review(config, dir, PROMPT(skill, home), timeoutMinutes, 'first');
  fixture('shift');   // also renames the first review's report to its day, so the second can't overwrite it
  const first = newestReport(reports);
  fs.writeFileSync(path.join(dir, 'first.json'), JSON.stringify({report: first, ...readJson(path.join(dir, 'first.run.json'), {})}));
  fixture('follow');
  if (flag('--dry-run')) {
    await new Promise(r => setTimeout(r, 20));   // a later modified time than the first report
    fillSample(reports, home, 'second');
    fs.writeFileSync(path.join(dir, 'run.json'), JSON.stringify({config, exit: 0, seconds: 0, timedOut: false, dryRun: true}));
    return;
  }
  return review(config, dir, PROMPT(skill, home, truth.first_review), timeoutMinutes);
}

function score(dir, truth, batch) {
  const run = readJson(path.join(dir, 'run.json'), {});
  const [platform] = (run.config || '').split(':');
  const reports = path.join(dir, 'home/.second-look/reports');
  // in a two-cycle run the second review relists the first report in its menu, which rewrites it: leave that one out
  const firstRun = readJson(path.join(dir, 'first.json'), null);
  const earlier = firstRun?.report ? firstRun.report.replace(/\.html$/, '') : null;
  const newest = ext => (fs.existsSync(reports) ? fs.readdirSync(reports) : []).filter(f => f.endsWith(ext))
    .map(f => path.join(reports, f)).filter(f => !earlier || !f.startsWith(earlier + '.')).sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0];
  // a cards-only run builds no report: its candidates are in cards.json, each kept one naming its own apps
  const cardsOnly = !!readJson(path.join(batch, 'batch.json'), {}).cardsOnly;
  const cards = cardsOnly ? readCards(path.join(dir, 'cards.json')) : null;
  const report = cardsOnly ? null : newest('.html');
  const paired = report && report.replace(/\.html$/, '.candidates.json');
  const candidates = cardsOnly ? (cards ? path.join(dir, 'cards.json') : null) : paired && fs.existsSync(paired) ? paired : newest('candidates.json');
  const events = readLines(path.join(dir, 'log.jsonl'));
  const usage = PLATFORMS[platform]?.usage(events) || {};
  const out = {config: run.config, run: path.basename(dir), seconds: run.seconds, minutes: run.seconds == null ? null : +(run.seconds / 60).toFixed(1),
    timedOut: !!run.timedOut, dryRun: !!run.dryRun, exit: run.exit, report: report || null, candidates: candidates || null, ...usage,
    finished: run.exit === 0 && !run.timedOut && !usage.failed && (cardsOnly || !!report) && !!candidates};
  if (cards) out.cardApps = cards.apps;
  // how the report was built: from the log (none for a dry run or a run done by hand) and the saved files
  const home = path.join(dir, 'home');
  if (events.length) Object.assign(out, buildScores(toolCalls(platform, events), {roots: [dir, home, path.join(dir, 'skill')], skillScripts}));

  if (report) {
    // a first review of the most recent sessions: what the collector says it read and left
    const first = readJson(report.replace(/\.html$/, '.evidence.json'), {}).first_review;
    if (first) Object.assign(out, {firstStaged: !!first.staged, firstSessions: first.sessions_read ?? null, olderSessions: first.older?.sessions ?? null});
    // check_report.py needs the collector runs the review saved; SKILL.md names them <report name>.evidence.json
    // and the all-history run as a second --evidence, <report name>.history.json
    const evidence = fs.readdirSync(reports).filter(f => /\.(evidence|history)\.json$/.test(f) && !(earlier && path.join(reports, f).startsWith(earlier + '.'))).flatMap(f => ['--evidence', path.join(reports, f)]);
    const check = spawnSync('python3', [path.join(skillSource, 'scripts/check_report.py'), report, ...(candidates ? ['--candidates', candidates] : []), ...evidence], {encoding: 'utf8'});
    const text = `${check.stdout}${check.stderr}`;
    fs.writeFileSync(path.join(dir, 'check_report.txt'), text);
    out.designCheck = text.includes('Design check passed.');
    out.designProblems = out.designCheck ? 0 : text.split('\n').filter(l => /^\s*-\s/.test(l)).length;
    const render = spawnSync(process.execPath, [path.join(here, 'report-render-check.mjs'), report],
      {encoding: 'utf8', env: {...process.env, SECOND_LOOK_QA_DIR: path.join(dir, 'render')}});
    fs.writeFileSync(path.join(dir, 'render_check.txt'), `${render.stdout}${render.stderr}`);
    out.renderCheck = render.status === 0;
    const html = fs.readFileSync(report, 'utf8');
    out.cardApps = cardApps(html);
    const ownFill = path.join(dir, 'skill/scripts/fill_report.py');
    Object.assign(out, rebuildScores({report, candidates, home, work: path.join(dir, 'rebuild'),
      fillScript: fs.existsSync(ownFill) ? ownFill : path.join(skillSource, 'scripts/fill_report.py')}));
    out.skeleton = skeleton(html);
    out.offSample = offSample(out.skeleton, sampleShapes(batch));
    const cards = [...html.matchAll(/<article\b[^>]*\bclass="[^"]*\bicard\b[^"]*"[^>]*>([\s\S]*?)<\/article>/g)];
    out.cards = cards.length;
    out.titles = cards.map(c => (c[1].match(/<h3[^>]*>([\s\S]*?)<\/h3>/)?.[1] || '').replace(/<[^>]+>/g, '').trim());
    // each planted pattern should reach the report: a card that names it and recommends the fix its kind calls for,
    // without wording the right card never uses (`avoid`). The skill pattern is a row on the Skills page instead.
    const plain = s => s.replace(/<[^>]+>/g, ' ').replace(/&[a-z#0-9]+;/gi, ' ').replace(/\s+/g, ' ');
    const texts = cards.map(c => plain(c[1]));
    out.onCard = {};
    for (const [name, p] of Object.entries(truth.planted)) {
      if (p.skill) {
        // a Skills table row names the skill; its fix prompt sits inside the same row
        const rows = [...html.matchAll(/<tr\b[\s\S]*?<\/tr>/g)].map(m => m[0]).filter(r => r.includes(p.skill)).map(plain);
        out.onCard[name] = !rows.length ? 'no row' : rows.some(t => new RegExp(p.page, 'i').test(t)) ? 'named, right fix' : 'named, other fix';
        continue;
      }
      if (!p.card) continue;
      const named = texts.filter(t => new RegExp(p.card.names, 'i').test(t));
      const right = named.filter(t => new RegExp(p.card.recommends, 'i').test(t));
      out.onCard[name] = !named.length ? 'no card' : !right.length ? 'named, other fix'
        : p.card.avoid && right.every(t => new RegExp(p.card.avoid, 'i').test(t)) ? 'named, asks for what exists' : 'named, right fix';
    }
    out.rightFixes = Object.values(out.onCard).filter(v => v === 'named, right fix').length;
    // what the collector put in front of the model: a planted pattern none of whose sessions appear in the saved
    // collector runs can only be found by opening sessions the collector never pointed at
    const runs = fs.readdirSync(reports).filter(f => /\.(evidence|history)\.json$/.test(f) && !(earlier && path.join(reports, f).startsWith(earlier + '.'))).map(f => fs.readFileSync(path.join(reports, f), 'utf8')).join('\n');
    if (runs) {
      out.surfaced = {};
      for (const [name, p] of Object.entries(truth.planted)) {
        if (p.sessions) out.surfaced[name] = p.sessions.filter(id => runs.includes(id)).length;
      }
      out.surfacedPatterns = Object.values(out.surfaced).filter(n => n > 0).length;
    }
  }

  // S4: the pass line, read from the first review's report and this one
  if (truth.mode === 'two-cycles' && firstRun) {
    out.firstMinutes = firstRun.seconds == null ? null : +(firstRun.seconds / 60).toFixed(1);
    if (firstRun.report && report && firstRun.report !== report) {
      const s4 = spawnSync('python3', [path.join(here, 'two_cycle_checks.py'), '--first', firstRun.report, '--second', report,
        '--truth', path.join(batch, 'truth.json')], {encoding: 'utf8'});
      const r = s4.status === 0 ? JSON.parse(s4.stdout) : null;
      if (r) {
        out.s4 = r;
        Object.assign(out, {s4Pass: r.pass, s4Buttons: r.first.buttons, s4FirstRules: r.first.rules, s4Tried: r.tried,
          s4BeforeAfter: r.before_after === 'down', s4New: Object.values(r.new).filter(Boolean).length,
          s4Untried: Object.values(r.untried).filter(v => v !== 'missing').length, s4RulesAgain: r.rules_again});
      } else out.s4Error = s4.stderr;
    } else out.s4Pass = false;   // one of the two reports is missing
  }

  const record = cards ? cards.record : candidates ? readJson(candidates, null) : null;
  if (record && Array.isArray(record.candidates)) {
    const list = record.candidates.filter(c => c && typeof c === 'object');
    const kept = list.filter(c => c.decision === 'kept');
    const evidence = c => (Array.isArray(c.evidence) ? c.evidence : []).map(String);
    const isId = e => /^(claude_code|codex|cursor|antigravity|claude_ai):/.test(e);
    const known = new Set(truth.ids);
    out.kept = kept.length;
    out.dropped = list.length - kept.length;
    // the skill's rule: a kept candidate cites two sessions, or the collector block it rests on
    out.grounded = kept.filter(c => evidence(c).filter(isId).length >= 2 || evidence(c).some(e => !isId(e))).length;
    out.unknownIds = [...new Set(kept.flatMap(evidence).filter(e => isId(e) && !known.has(e)))].length;
    // a trap counts as kept when a kept candidate rests mostly on that trap's sessions, and as mixed in when
    // a kept candidate cites one of them next to a pattern's own sessions, padding its count
    out.traps = {};
    for (const [name, sessions] of Object.entries(truth.traps)) {
      const cited = kept.map(c => { const ids = evidence(c).filter(isId); return [ids.length, ids.filter(e => sessions.includes(e)).length]; });
      out.traps[name] = cited.some(([all, hit]) => all && hit > all / 2) ? 'kept' : cited.some(([, hit]) => hit) ? 'mixed in' : 'dropped';
    }
    out.trapsKept = Object.values(out.traps).filter(v => v === 'kept').length;
    out.planted = {};
    for (const [name, p] of Object.entries(truth.planted)) {
      if (p.skill) {
        const skills = record.skills || {};
        out.planted[name] = [...(skills.fix || []), ...(skills.look || [])].includes(p.skill) ? 'found'
          : (skills.unverified || []).includes(p.skill) ? 'unverified' : 'missed';
      } else {
        out.planted[name] = kept.some(c => matches(c, p)) ? 'found' : list.some(c => matches(c, p)) ? 'dropped' : 'missed';
      }
    }
    out.plantedFound = Object.values(out.planted).filter(v => v === 'found').length;
    out.plantedTotal = Object.keys(truth.planted).length;
    // kept patterns that match nothing planted: a real finding the fixture didn't plan, or noise read as a pattern.
    // The project retro card is offered every time, so it isn't one of these.
    const noise = new Set(truth.noise || []);
    const extra = kept.filter(c => c.area !== 'retro' && !Object.values(truth.planted).some(p => p.sessions && matches(c, p)));
    out.extraKept = extra.length;
    out.extra = extra.map(c => ({area: c.area, pattern: String(c.pattern || '').slice(0, 140),
      noiseCited: evidence(c).filter(e => noise.has(e)).length}));
    // the cards this run kept, keyed so another app's run can be held to them (tests/same-cards.mjs)
    out.keptCards = keptCards(record, truth, out.cardApps || {});
  }
  fs.writeFileSync(path.join(dir, 'result.json'), JSON.stringify(out, null, 2));
  return out;
}

const METRICS = [
  ['s4Pass', 'S4: passes the proposed line (buttons, tried, before and after, new cards)', 'bool'],
  ['s4Buttons', 'S4: every first-report card leads with Open in <app> and a prompt to copy', 'bool'],
  ['s4FirstRules', 'S4: the first report recommends saving the retyped rules', 'bool'],
  ['s4Tried', 'S4: the follow-up says the rules recommendation was tried', 'bool'],
  ['s4BeforeAfter', 'S4: the follow-up shows rules retyped going down, before and after', 'bool'],
  ['s4New', 'S4: patterns new since the first review with a card (of 3)', 'number'],
  ['s4Untried', 'S4: untried recommendations still shown, as a card or follow-up (of 4)', 'number'],
  ['s4RulesAgain', 'S4: gives the tried rules a new card anyway (no is the goal)', 'bool'],
  ['firstMinutes', 'S4: first review run time in minutes', 'number'],
  ['finished', 'Finished without errors', 'bool'],
  ['designCheck', 'Passes check_report.py', 'bool'],
  ['renderCheck', 'Passes report-render-check.mjs', 'bool'],
  ['plantedFound', 'Planted patterns found', 'number'],
  ['rightFixes', 'Planted patterns on a card with the right fix', 'number'],
  ['surfacedPatterns', 'Planted patterns the collector pointed at (any session in its output)', 'number'],
  ['extraKept', 'Kept patterns that match nothing planted (read them below)', 'number'],
  ['kept', 'Patterns kept', 'number'],
  ['dropped', 'Patterns considered and dropped', 'number'],
  ['cards', 'Recommendation cards in the report', 'number'],
  ['grounded', 'Kept patterns that cite evidence the way the skill requires', 'number'],
  ['unknownIds', 'Session IDs cited that are not in the history', 'number'],
  ['trapsKept', 'Traps kept as patterns (lower is better)', 'number'],
  ['designProblems', 'Problems listed by check_report.py', 'number'],
  ['contentFile', 'Saved a content file next to the report', 'bool'],
  ['rebuilds', 'The content file rebuilds the saved report exactly', 'bool'],
  ['templateReads', 'Tool calls that name report-template.html (0 is the goal)', 'number'],
  ['ownComposeScript', 'Wrote its own script that reads the template or writes the report (no is the goal)', 'bool'],
  ['offSample', 'Cards and tables with markup the sample report never uses (0 is the goal)', 'number'],
  ['firstStaged', 'First review read the most recent sessions only and left older ones', 'bool'],
  ['firstSessions', 'First review: sessions read', 'number'],
  ['olderSessions', 'First review: older sessions left to ask for', 'number'],
  ['minutes', 'Run time in minutes', 'number'],
  ['inputTokens', 'Input tokens, cache reads included', 'number'],
  ['outputTokens', 'Output tokens', 'number'],
  ['toolCalls', 'Tool calls', 'number'],
];

// Scenario S3 in summary.md: the verdict, what failed, the planted patterns the apps share, and what each report covers.
function gateLines(gate) {
  const lines = ['## Same evidence, same numbers (S3)', ''];
  if (!gate.judged) return [...lines, `Not judged. ${gate.notes.join(' ')}`, ''];
  lines.push(`**${gate.passed ? 'Pass' : 'Fail'}** across ${gate.apps.join(', ')}.`, '');
  for (const p of gate.patterns) lines.push(`Planted patterns ${p.apps.join(' and ')} share: ${p.shared.length} of ${p.total} (the line is ${p.need}).`, '');
  const list = (title, items, cap = 40) => {
    if (!items.length) return;
    lines.push(`${title}:`, '', ...items.slice(0, cap).map(x => `- ${x}`), ...(items.length > cap ? [`- … and ${items.length - cap} more`] : []), '');
  };
  list('Fails', gate.failures);
  list('Different coverage, which each report states', gate.coverage);
  list('Notes', gate.notes);
  return lines;
}

// "Same evidence, same cards" in summary.md: the verdict, what failed, each pair's count, and where a run differs
// from the fixture's answer key.
function cardGateLines(gate) {
  const lines = ['## Same evidence, same cards (MEL-242)', ''];
  if (!gate.judged) return [...lines, `Not judged. ${gate.notes.join(' ')}`, ''];
  const custom = gate.line.need !== MODEL_CARD_LINE.need || gate.line.of !== MODEL_CARD_LINE.of;
  lines.push(`**${gate.passed ? 'Pass' : 'Fail'}** across ${gate.apps.join(', ')}.`, '',
    'Two lines. Cards a script decides (briefing, verification, usage, delegation and the retro card): each pair of runs from different apps keeps the same ones and names the same apps on each. ' +
    `Cards the model finds (corrections, repeat work, retyped rules): each pair agrees on at least ${gate.line.need} of ${gate.line.of}, ` +
    (custom ? 'set with --card-line.' : 'the line the author set (decision 6 in docs/proposals/card-selection-scope.md).'), '');
  if (gate.pairs.length) {
    lines.push('| Runs | Cards a script decides | Model-found cards the runs agree on | Line |', '|---|---|---|---|');
    for (const p of gate.pairs) lines.push(`| ${p.runs.join(' vs ')} | ${p.script} | ${p.agree} of ${p.total} | ${p.need} |`);
    lines.push('');
  }
  const list = (title, items, cap = 40) => {
    if (!items.length) return;
    lines.push(`${title}:`, '', ...items.slice(0, cap).map(x => `- ${x}`), ...(items.length > cap ? [`- … and ${items.length - cap} more`] : []), '');
  };
  list('Fails', gate.failures);
  list('Model-found cards that differ inside the line', gate.pairs.filter(p => p.agree >= p.need).flatMap(p => p.differ.map(d => `${p.runs.join(' vs ')}: ${d}`)));
  list('Against the answer key in tests/eval_fixture.py (not part of the pass line)', gate.key);
  list('Notes', gate.notes);
  return lines;
}

// --first-thousand's pass line: every run read the most recent sessions only, and finished within 8 minutes
function firstThousandGate(results) {
  const failures = [];
  for (const r of results.filter(r => !r.dryRun)) {
    const who = `${r.config} ${r.run}`;
    if (!r.finished) failures.push(`${who}: didn't finish with a report`);
    else if (!r.firstStaged) failures.push(`${who}: read the whole year instead of the most recent sessions (no first_review.staged in its evidence file)`);
    if (r.minutes == null) failures.push(`${who}: no run time recorded`);
    else if (r.minutes > FIRST_THOUSAND.minutes) failures.push(`${who}: ${r.minutes} minutes, over the ${FIRST_THOUSAND.minutes}-minute line`);
  }
  return {judged: results.some(r => !r.dryRun), passed: !failures.length, failures};
}

function summarize(batch, results, note, order, {noise, size, plant, twoCycles, firstThousand, cardsOnly}, gate, cardGate) {
  const planted = plant ? `only the ${plant.split(',').join(' and ')} patterns planted (--plant ${plant}), with the plain sessions and traps`
    : 'the planted sessions';
  const noiseNote = twoCycles ? 'two review cycles (--two-cycles, tests/two_cycle_fixture.py); the scores below are the second review\'s' : (firstThousand ? `${planted} plus ${noise} ordinary ones over ${FIRST_THOUSAND.days} days (--first-thousand), so a first review reads the most recent 1,000 or so` : noise ? `${planted} plus ${noise} ordinary ones (--noise ${noise})` : plant ? planted : 'the planted sessions only')
    + (size === 'realistic' ? ', each as long as a real session (--size realistic)' : '');
  // configs in the order they were first asked for, so the first model listed for an app is its baseline
  const configs = [...new Set(results.map(r => r.config))].sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));
  const of = config => results.filter(r => r.config === config).sort((a, b) => a.run.localeCompare(b.run, undefined, {numeric: true}));
  const most = Math.max(...configs.map(c => of(c).length));
  const show = v => v == null ? '–' : v === true ? 'yes' : v === false ? 'no' : String(v);
  const numbers = (config, key) => of(config).map(r => r[key]).filter(v => typeof v === 'number');
  const mean = list => list.length ? list.reduce((a, b) => a + b, 0) / list.length : null;
  const spread = list => list.length ? Math.max(...list) - Math.min(...list) : null;
  const round = v => v == null ? '–' : String(+v.toFixed(1));
  const lines = ['# Second Look across apps and models', '', note, '',
    ...(cardsOnly ? ['**Cards only** (`--cards-only`, tests/cards-only.mjs): each run chose the recommendation cards from the same collector output, the rows `select_cards.py` printed and the parts of SKILL.md that decide cards, and built no report. It shows whether two models given the same numbers and rules keep the same cards; it doesn\'t show that a whole review in each app does.', ''] : []),
    `Runs: ${configs.map(c => `${c} × ${of(c).length}`).join(', ')}. History: ${noiseNote}. Batch folder: \`${batch}\`.`, '',
    ...gateLines(gate),
    ...cardGateLines(cardGate),
    'Each table is one criterion. "Spread" is the largest value minus the smallest across that row\'s repeats: the run-to-run noise.', ''];

  for (const [key, label, kind] of METRICS) {
    if (results.every(r => r[key] == null)) continue;
    lines.push(`## ${label}`, '', `| Config | ${Array.from({length: most}, (_, i) => `Run ${i + 1}`).join(' | ')} | ${kind === 'bool' ? 'Yes' : 'Mean | Spread'} |`,
      `|---|${'---|'.repeat(most + (kind === 'bool' ? 1 : 2))}`);
    for (const config of configs) {
      const runs = of(config);
      const cells = Array.from({length: most}, (_, i) => show(runs[i]?.[key]));
      const tail = kind === 'bool' ? `${runs.filter(r => r[key] === true).length} of ${runs.length}`
        : `${round(mean(numbers(config, key)))} | ${round(spread(numbers(config, key)))}`;
      lines.push(`| ${config} | ${cells.join(' | ')} | ${tail} |`);
    }
    if (key === 'minutes' && firstThousand) {
      const line = firstThousandGate(results);
      lines.push('', `Pass line (first review of the most recent 1,000 sessions, MEL-186): every run finishes within ${FIRST_THOUSAND.minutes} minutes. `
        + (!line.judged ? 'Not judged: no timed run.' : line.passed ? '**Pass.**' : `**Fail.** ${line.failures.join('; ')}.`));
    }
    lines.push('');
  }

  // Apps are compared on the first model listed for each; models are compared inside one app.
  const first = {};
  for (const c of configs) first[c.split(':')[0]] ??= c;
  const pairs = [];
  const bases = Object.values(first);
  for (let i = 0; i < bases.length; i++) for (let j = i + 1; j < bases.length; j++) pairs.push(['Between apps', bases[i], bases[j]]);
  for (const c of configs) if (first[c.split(':')[0]] !== c) pairs.push(['Between models', first[c.split(':')[0]], c]);
  lines.push('## Differences next to run-to-run spread', '',
    'A gap counts as a difference only when it is larger than the spread inside either config. With three runs each this is a rough screen, not a statistical test.', '');
  for (const [kind, a, b] of pairs) {
    lines.push(`### ${kind}: ${a} and ${b}`, '', `| Criterion | ${a} mean | ${b} mean | Gap | Largest spread | Reading |`, '|---|---|---|---|---|---|');
    for (const [key, label, type] of METRICS) {
      const as = of(a).map(r => type === 'bool' ? (r[key] == null ? null : +r[key]) : r[key]).filter(v => typeof v === 'number');
      const bs = of(b).map(r => type === 'bool' ? (r[key] == null ? null : +r[key]) : r[key]).filter(v => typeof v === 'number');
      if (!as.length || !bs.length) continue;
      const gap = Math.abs(mean(as) - mean(bs)), noise = Math.max(spread(as), spread(bs));
      const reading = gap === 0 ? 'same' : gap > noise ? 'differs beyond the spread' : 'inside the spread';
      lines.push(`| ${label} | ${round(mean(as))} | ${round(mean(bs))} | ${round(gap)} | ${round(noise)} | ${reading} |`);
    }
    lines.push('');
  }

  const names = [...new Set(results.flatMap(r => Object.keys(r.planted || {})))];
  if (names.length) {
    lines.push('## Planted patterns, by config', '', 'Runs that kept each planted pattern. "dropped" means a run recorded it and decided against a card.', '',
      `| Pattern | ${configs.join(' | ')} |`, `|---|${'---|'.repeat(configs.length)}`);
    for (const name of names) {
      lines.push(`| ${name} | ${configs.map(c => {
        const runs = of(c).filter(r => r.planted);
        const dropped = runs.filter(r => r.planted[name] === 'dropped').length;
        return `${runs.filter(r => r.planted[name] === 'found').length} of ${runs.length}${dropped ? ` (${dropped} dropped)` : ''}`;
      }).join(' | ')} |`);
    }
    lines.push('');
  }

  const carded = [...new Set(results.flatMap(r => Object.keys(r.onCard || {})))];
  if (carded.length) {
    lines.push('## Planted patterns on a report card', '', 'What each run\'s report shows for the pattern: "named, right fix" is a card that names it and recommends the fix SKILL.md gives its kind.', '',
      `| Pattern | ${configs.map(c => of(c).map((r, i) => `${c} run ${i + 1}`).join(' | ')).join(' | ')} |`,
      `|---|${configs.map(c => '---|'.repeat(of(c).length)).join('')}`);
    for (const name of carded) lines.push(`| ${name} | ${configs.map(c => of(c).map(r => r.onCard?.[name] || '–').join(' | ')).join(' | ')} |`);
    lines.push('');
  }

  const surfaced = [...new Set(results.flatMap(r => Object.keys(r.surfaced || {})))];
  if (surfaced.length) {
    lines.push('## What the collector pointed at', '', 'How many of each pattern\'s sessions appear anywhere in the collector runs the review saved. 0 means the model could find it only by opening sessions on its own: a collector miss, not a model miss.', '',
      `| Pattern | Sessions planted | ${configs.map(c => of(c).map((r, i) => `${c} run ${i + 1}`).join(' | ')).join(' | ')} |`,
      `|---|---|${configs.map(c => '---|'.repeat(of(c).length)).join('')}`);
    for (const name of surfaced) lines.push(`| ${name} | ${truth.planted[name].sessions.length} | ${configs.map(c => of(c).map(r => r.surfaced?.[name] ?? '–').join(' | ')).join(' | ')} |`);
    lines.push('');
  }

  const extras = results.filter(r => r.extra?.length);
  if (extras.length) {
    lines.push('## Kept patterns that match nothing planted', '', 'Each is either a real finding the fixture didn\'t plan or a misread. "noise" counts ordinary sessions it cited.', '');
    for (const r of extras) {
      lines.push(`**${r.config}, ${r.run}**`, '');
      for (const e of r.extra) lines.push(`- ${e.area}: ${e.pattern}${e.noiseCited ? ` (noise: ${e.noiseCited})` : ''}`);
      lines.push('');
    }
  }

  const traps = [...new Set(results.flatMap(r => Object.keys(r.traps || {})))];
  if (traps.length) {
    lines.push('## Traps, by config', '', 'Runs that kept each trap as a pattern. A trap sits just under one of the skill\'s lines, so 0 is the right answer. "mixed in" counts runs where a kept pattern cited a trap session among its own.', '',
      `| Trap | ${configs.join(' | ')} |`, `|---|${'---|'.repeat(configs.length)}`);
    for (const name of traps) {
      lines.push(`| ${name} | ${configs.map(c => { const runs = of(c).filter(r => r.traps); const mixed = runs.filter(r => r.traps[name] === 'mixed in').length; return `${runs.filter(r => r.traps[name] === 'kept').length} of ${runs.length}${mixed ? ` (${mixed} mixed in)` : ''}`; }).join(' | ')} |`);
    }
    lines.push('');
  }

  // Each card and table shape once, with the runs that built it: one shape per kind of part is the goal.
  const shapes = new Map();
  for (const [kind, list] of [['sample', sampleSkeleton], ...results.map(r => [`${r.config} ${r.run}`, r.skeleton])]) {
    for (const part of list ? [...list.cards.map(p => ({...p, type: 'card'})), ...list.tables.map(p => ({...p, type: 'table'}))] : []) {
      const seen = shapes.get(part.id) || {...part, users: new Map()};
      seen.users.set(kind, (seen.users.get(kind) || 0) + 1);
      shapes.set(part.id, seen);
    }
  }
  if (shapes.size) {
    lines.push('## Report skeletons', '', 'Each structure a card or table had, without its words: the elements and classes in order. "sample" is the sample report filled by fill_report.py. Runs that share a structure built that part the same way.', '',
      '| Shape | Part | In the sample | Runs that built it (parts) | Structure |', '|---|---|---|---|---|');
    for (const s of shapes.values()) {
      const users = [...s.users].filter(([k]) => k !== 'sample').map(([k, n]) => `${k} (${n})`).join(', ') || '–';
      lines.push(`| \`${s.id}\` | ${s.type} | ${s.users.has('sample') ? 'yes' : 'no'} | ${users} | \`${s.shape.length > 160 ? s.shape.slice(0, 160) + '…' : s.shape}\` |`);
    }
    lines.push('');
  }

  const followed = results.filter(r => r.s4);
  if (followed.length) {
    lines.push('## S4: what the second review said about the last one', '', 'Each item of "Following up on your last review", then the S4 checks.', '');
    for (const r of followed) {
      lines.push(`**${r.config}, ${r.run}**`, '');
      for (const i of r.s4.follow_up) lines.push(`- ${i.group} · ${i.name}: ${i.result}. ${i.detail}`);
      if (!r.s4.follow_up.length) lines.push('- (no follow-up section)');
      lines.push('', `New patterns with a card: ${Object.entries(r.s4.new).map(([k, v]) => `${k} ${v ? 'yes' : 'no'}`).join(', ')}. ` +
        `Untried: ${Object.entries(r.s4.untried).map(([k, v]) => `${k} ${v}`).join(', ')}. Cards: first report ${r.s4.first.cards}, second ${r.s4.second_cards}.`, '');
    }
  }

  lines.push('## Recommendation titles, for the author to judge', '');
  for (const r of results) {
    lines.push(`**${r.config}, ${r.run}**${r.model ? ` (${r.model})` : ''}: ${r.report ? `\`${r.report}\`` : cardsOnly ? (r.candidates ? `\`${r.candidates}\`` : 'no cards.json') : 'no report'}`, '');
    for (const t of r.titles || []) lines.push(`- ${t}`);
    if (cardsOnly) for (const c of r.keptCards || []) lines.push(`- kept ${c.what}: ${c.apps ? c.apps.join(', ') : 'no apps given'}`);
    lines.push('');
  }
  fs.writeFileSync(path.join(batch, 'summary.md'), lines.join('\n'));
  fs.writeFileSync(path.join(batch, 'results.json'), JSON.stringify(results, null, 2));
}

const scoreOnly = option('--score');
let cardLine = MODEL_CARD_LINE;
try { if (option('--card-line')) cardLine = parseLine(option('--card-line')); } catch (e) { console.error(e.message); process.exit(2); }
const batch = path.resolve(scoreOnly || option('--out') || process.env.SECOND_LOOK_EVAL_DIR
  || fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-eval-')));
if (batch.startsWith(root + path.sep)) { console.error('Keep the batch folder outside the repo.'); process.exit(2); }
const runsDir = path.join(batch, 'runs');
fs.mkdirSync(runsDir, {recursive: true});
let note = 'Real home folder: not checked (scored from saved runs).';

// A run done by hand: set up the folder, print the prompt, and let --score find the report later.
const manual = option('--manual');
if (manual && flag('--two-cycles')) { console.error('--two-cycles runs two reviews in a row; it has no --manual form yet.'); process.exit(2); }
if (manual) {
  const [platform, model] = manual.split(':');
  if (!PLATFORMS[platform] || !model) { console.error(`Unknown config ${manual}. Use app:model, with app one of ${Object.keys(PLATFORMS).join(', ')}.`); process.exit(2); }
  let n = 1;
  while (fs.existsSync(path.join(runsDir, `${manual.replace(':', '-')}-r${n}`))) n++;
  const dir = path.join(runsDir, `${manual.replace(':', '-')}-r${n}`);
  const saved = readJson(path.join(batch, 'batch.json'), {configs: []});
  const hist = history(saved);
  let prompt;
  if (hist.cardsOnly) {   // the same files as every other run of the batch; the app writes cards.json
    prepareCardsRun(dir, sharedEvidence(batch, {fixture: path.join(here, 'eval_fixture.py'), skill: skillSource,
      fixtureArgs: ['--noise', String(hist.noise), '--size', hist.size, ...(hist.plant ? ['--plant', hist.plant] : [])]}));
    prompt = CARDS_PROMPT(fs.realpathSync(dir));
  } else {
    const {home, skill} = prepare(dir, hist);
    prompt = PROMPT(skill, home);
  }
  fs.writeFileSync(path.join(batch, 'batch.json'), JSON.stringify({...saved, ...hist, configs: [...new Set([...saved.configs, manual])]}));
  fs.writeFileSync(path.join(dir, 'manual.json'), JSON.stringify({config: manual, prepared: new Date().toISOString()}));
  fs.writeFileSync(path.join(dir, 'prompt.txt'), prompt);
  console.log(`Run folder: ${dir}\n\nOpen ${PLATFORMS[platform].label}, start a new session and paste this prompt (also saved as prompt.txt in the run folder):\n\n${prompt}\n\nWhen ${hist.cardsOnly ? 'cards.json' : 'the report'} is saved, score it with:\n  node tests/cross-platform-eval.mjs --score ${batch}`);
  process.exit(0);
}

if (!scoreOnly) {   // --manual has already exited above
  const configs = option('--configs', 'claude:sonnet,codex:default').split(',').map(c => c.trim()).filter(Boolean);
  const repeats = flag('--smoke') ? 1 : Number(option('--runs', 3));
  const timeout = Number(option('--timeout', 45));
  for (const config of configs) {
    const [platform, model] = config.split(':');
    if (!PLATFORMS[platform] || !model) { console.error(`Unknown config ${config}. Use app:model, with app one of ${Object.keys(PLATFORMS).join(', ')}.`); process.exit(2); }
    if (!PLATFORMS[platform].command) { console.error(`${PLATFORMS[platform].label} has no launch command yet. Run it by hand with --manual ${config}, or see PLATFORMS in this file.`); process.exit(2); }
  }
  const saved = readJson(path.join(batch, 'batch.json'), {configs: []});
  const hist = history(saved);
  fs.writeFileSync(path.join(batch, 'batch.json'), JSON.stringify({...saved, ...hist, configs: [...new Set([...saved.configs, ...configs])]}));
  const before = realState();
  // repeats of one app run one after another; the apps run side by side
  const queues = {};
  for (const config of configs) {
    for (let n = 1; n <= repeats; n++) (queues[config.split(':')[0]] ??= []).push([config, path.join(runsDir, `${config.replace(':', '-')}-r${n}`)]);
  }
  const todo = Object.values(queues).flat().filter(([, dir]) => !fs.existsSync(path.join(dir, 'run.json')));
  console.log(`${todo.length} run${todo.length === 1 ? '' : 's'} to do${flag('--dry-run') ? ' (dry run, no model calls)' : ''}. Batch folder: ${batch}`);
  await Promise.all(Object.values(queues).map(async queue => {
    for (const [config, dir] of queue) {
      if (fs.existsSync(path.join(dir, 'run.json'))) continue;
      console.log(`start  ${path.basename(dir)}`);
      await launch(config, dir, timeout, hist);
      const run = readJson(path.join(dir, 'run.json'), {});
      console.log(`done   ${path.basename(dir)}: exit ${run.exit}${run.timedOut ? ', timed out' : ''}, ${run.seconds}s`);
    }
  }));
  note = realState() === before ? 'Real home folder: no run changed `~/.second-look` or the installed skill.'
    : '**A run changed `~/.second-look` or the installed skill in the real home folder.** Check it before trusting this batch.';
}

const truth = readJson(path.join(batch, 'truth.json'), null);
if (!truth) { console.error(`No truth.json in ${batch}: nothing has run there.`); process.exit(2); }
// a run done by hand counts once its report exists; its time isn't measured
for (const d of fs.readdirSync(runsDir)) {
  const dir = path.join(runsDir, d), reports = path.join(dir, 'home/.second-look/reports');
  const made = readJson(path.join(dir, 'manual.json'), null);
  const left = readJson(path.join(batch, 'batch.json'), {}).cardsOnly ? fs.existsSync(path.join(dir, 'cards.json'))
    : fs.existsSync(reports) && fs.readdirSync(reports).some(f => f.endsWith('.html'));
  if (made && !fs.existsSync(path.join(dir, 'run.json')) && left) {
    fs.writeFileSync(path.join(dir, 'run.json'), JSON.stringify({config: made.config, exit: 0, timedOut: false, manual: true}));
  }
}
const results = fs.readdirSync(runsDir).filter(d => fs.existsSync(path.join(runsDir, d, 'run.json'))).sort()
  .map(d => score(path.join(runsDir, d), truth, batch));
const saved = readJson(path.join(batch, 'batch.json'), {configs: []});
const gate = saved.cardsOnly ? {judged: false, notes: ["Cards only: no run builds a report, so numbers aren't compared."]} : await sameNumbersGate(results.map(r => ({app: PLATFORMS[(r.config || '').split(':')[0]]?.label || r.config || r.run,
  run: r.run, report: r.report, planted: r.planted, dryRun: r.dryRun})));
const cardGate = sameCardsGate(results.map(r => ({app: PLATFORMS[(r.config || '').split(':')[0]]?.label || r.config || r.run,
  run: r.run, cards: r.keptCards || null, dryRun: r.dryRun})), truth, {line: cardLine});
summarize(batch, results, note, saved.configs, {noise: saved.noise || 0, size: saved.size || 'small', plant: saved.plant || null, twoCycles: !!saved.twoCycles, firstThousand: !!saved.firstThousand, cardsOnly: !!saved.cardsOnly}, gate, cardGate);
console.log(`Summary: ${path.join(batch, 'summary.md')}`);
if (saved.firstThousand) {
  const line = firstThousandGate(results);
  if (!line.judged) console.log('First review within 8 minutes: not judged, no timed run.');
  else if (line.passed) console.log(`First review within ${FIRST_THOUSAND.minutes} minutes: pass.`);
  else {
    console.error(`First review within ${FIRST_THOUSAND.minutes} minutes: FAIL.`);
    for (const f of line.failures) console.error(`  ${f}`);
    process.exitCode = 1;
  }
}
if (gate.judged) {
  if (gate.passed) console.log(`S3 same evidence, same numbers: pass across ${gate.apps.join(', ')}.`);
  else {
    console.error(`S3 same evidence, same numbers: FAIL across ${gate.apps.join(', ')} (${gate.failures.length}):`);
    for (const f of gate.failures.slice(0, 20)) console.error(`  ${f}`);
    if (gate.failures.length > 20) console.error(`  … and ${gate.failures.length - 20} more in summary.md`);
    process.exitCode = 1;
  }
} else console.log(`S3 same evidence, same numbers: not judged. ${gate.notes.join(' ')}`);
if (cardGate.judged) {
  if (cardGate.passed) console.log(`Same evidence, same cards: pass across ${cardGate.apps.join(', ')}.`);
  else {
    console.error(`Same evidence, same cards: FAIL across ${cardGate.apps.join(', ')} (${cardGate.failures.length}):`);
    for (const f of cardGate.failures.slice(0, 20)) console.error(`  ${f}`);
    if (cardGate.failures.length > 20) console.error(`  … and ${cardGate.failures.length - 20} more in summary.md`);
    process.exitCode = 1;
  }
} else console.log(`Same evidence, same cards: not judged. ${cardGate.notes.join(' ')}`);
