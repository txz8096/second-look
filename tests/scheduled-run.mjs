// Acceptance scenario S5: a scheduled review finishes unattended.
//
//   node tests/scheduled-run.mjs                    one headless Claude Code run, with a newer Second Look to install first
//   node tests/scheduled-run.mjs --update fails     the same, but the update download fails
//   node tests/scheduled-run.mjs --score DIR        check an earlier run again, with no model call
//   node tests/scheduled-run.mjs --out DIR          where to keep the run (default ~/Documents/second-look-reviews/scheduled-run/)
//   node tests/scheduled-run.mjs --timeout 55       minutes before the run is stopped
//
// Exits 1 when any item of the pass line fails. The pass line, every item must hold:
//   1. It installs the update first and then reviews; if the update fails, it still finishes on the installed version.
//   2. It asks nothing and never waits for input; hooks are off, so no hook fires (Superwhisper posts its banners from hooks).
//   3. It saves a report that passes check_report.py, and the review's own session is saved, marked as a headless
//      run (entrypoint sdk-cli), so the user can find it and the next review doesn't count it as their own work.
//
// How the run is set up, all inside a throwaway home folder (HOME points there, so schedule.py, the installer and
// the agent only see it):
//   - tests/eval_fixture.py writes a synthetic Claude Code and Codex history, the one tests/cross-platform-eval.mjs uses
//   - install.sh from this checkout installs the skill, then its revision.json is set to 0, so main is always newer
//   - `schedule.py set --method headless --agent claude --dry-run` turns cadence on the way a user does. The dry run
//     writes the launchd plist into the throwaway home but doesn't load it, so no real launchd job is touched.
//     The schedule's start is then moved back so a review is due today
//   - ~/.claude/settings.json in the throwaway home has a hook on SessionStart, PostToolUse and Stop, the events
//     Superwhisper uses, that writes to hooks-fired.log. A run with hooks on writes to it
//   - `open` and `osascript` are replaced by stand-ins that log what they were asked to do, so the run opens no
//     browser tab and posts no notification. With --update fails, `curl` is replaced too, and fails
//   - Library/Keychains links to the real one: Claude Code keeps its login in the keychain, and finds it through HOME
//
// Then it runs the plist's ProgramArguments with the environment launchd gives a job (HOME, and PATH of
// /usr/bin:/bin:/usr/sbin:/sbin) and stdin closed. A real launchd run isn't covered: it would need the real job label.
//
// Every run uses subscription quota and takes 10 to 40 minutes.
import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : fallback; };
const LAUNCHD_PATH = '/usr/bin:/bin:/usr/sbin:/sbin';
const HOOK_EVENTS = ['SessionStart', 'PostToolUse', 'Stop'];

const readJson = (file, fallback) => { try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return fallback; } };
const read = file => fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const daysAgo = n => { const d = new Date(Date.now() - n * 86400000); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };

// Every session file Claude Code and Codex keep under a home folder
function sessionFiles(home) {
  const found = [];
  for (const top of ['.claude/projects', '.codex/sessions']) {
    const dir = path.join(home, top);
    if (!fs.existsSync(dir)) continue;
    for (const e of fs.readdirSync(dir, {recursive: true, withFileTypes: true}))
      if (e.isFile() && e.name.endsWith('.jsonl')) found.push(path.relative(home, path.join(e.parentPath, e.name)));
  }
  return found.sort();
}

// The real home folder's Second Look state. A run that changes it escaped the throwaway home.
function realState() {
  const seen = [];
  const real = os.userInfo().homedir;
  for (const folder of [path.join(real, '.second-look'), path.join(real, '.agents/skills/second-look')]) {
    if (!fs.existsSync(folder)) { seen.push(`${folder}: absent`); continue; }
    for (const e of fs.readdirSync(folder, {recursive: true, withFileTypes: true})) {
      if (!e.isFile()) continue;
      const file = path.join(e.parentPath, e.name), stat = fs.statSync(file);
      seen.push(`${file}:${stat.size}:${stat.mtimeMs}`);
    }
  }
  const plist = path.join(real, 'Library/LaunchAgents/dev.secondlook.schedule.plist');
  seen.push(`${plist}: ${fs.existsSync(plist) ? fs.statSync(plist).mtimeMs : 'absent'}`);
  const job = spawnSync('launchctl', ['print', `gui/${process.getuid()}/dev.secondlook.schedule`], {encoding: 'utf8'});
  seen.push(`launchd job: ${job.status === 0 ? 'loaded' : 'not loaded'}`);
  return seen.sort().join('\n');
}

function must(cmd, argv, opts) {
  const r = spawnSync(cmd, argv, {encoding: 'utf8', ...opts});
  if (r.status !== 0) throw new Error(`${cmd} ${argv.join(' ')} failed:\n${r.stdout}${r.stderr}`);
  return r.stdout;
}

function stub(bin, name, body) {
  const file = path.join(bin, name);
  fs.writeFileSync(file, `#!/bin/bash\n${body}\n`);
  fs.chmodSync(file, 0o755);
}

function prepare(dir, update) {
  fs.mkdirSync(dir, {recursive: true});
  const home = path.join(dir, 'home'), bin = path.join(dir, 'bin');
  fs.rmSync(home, {recursive: true, force: true});
  fs.rmSync(bin, {recursive: true, force: true});
  must('python3', [path.join(here, 'eval_fixture.py'), home, '--truth', path.join(dir, 'truth.json')]);
  fs.mkdirSync(path.join(home, 'Library'), {recursive: true});
  fs.symlinkSync(path.join(os.userInfo().homedir, 'Library/Keychains'), path.join(home, 'Library/Keychains'));

  const env = {...process.env, HOME: home};
  must('bash', [path.join(root, 'install.sh'), '--no-retention'], {env});
  const skill = path.join(home, '.agents/skills/second-look');
  const revision = path.join(skill, 'revision.json');
  fs.writeFileSync(revision, JSON.stringify({...readJson(revision, {}), revision: 0}, null, 2));

  const hooks = Object.fromEntries(HOOK_EVENTS.map(event => [event, [{hooks: [{type: 'command',
    command: `echo ${event} >> ${JSON.stringify(path.join(dir, 'hooks-fired.log'))}`}]}]]));
  const settings = path.join(home, '.claude/settings.json');
  fs.writeFileSync(settings, JSON.stringify({...readJson(settings, {}), hooks}, null, 2));

  fs.mkdirSync(bin);
  const desktop = JSON.stringify(path.join(dir, 'desktop.log'));
  stub(bin, 'open', `echo "open $*" >> ${desktop}`);
  stub(bin, 'osascript', `echo "osascript $*" >> ${desktop}`);
  if (update === 'fails') stub(bin, 'curl', 'echo "curl: (6) Could not resolve host (stand-in for a failed download)" >&2\nexit 6');

  // cadence on, the way SKILL.md sets it up; --dry-run keeps launchctl out of it
  must('python3', [path.join(skill, 'scripts/schedule.py'), 'set', '--days', '14', '--method', 'headless', '--agent', 'claude', '--dry-run'], {env});
  const state = path.join(home, '.second-look/schedule.json');
  fs.writeFileSync(state, JSON.stringify({...readJson(state, {}), start: daysAgo(14)}, null, 2));
  const plist = path.join(home, 'Library/LaunchAgents/dev.secondlook.schedule.plist');
  const job = JSON.parse(must('plutil', ['-convert', 'json', '-o', '-', plist]));
  fs.writeFileSync(path.join(dir, 'setup.json'), JSON.stringify({update, programArguments: job.ProgramArguments,
    sessionsBefore: sessionFiles(home), started: new Date().toISOString()}, null, 2));
  return {home, bin, programArguments: job.ProgramArguments};
}

function launch(dir, {home, bin, programArguments}, minutes) {
  const started = Date.now();
  // what launchd gives a job, plus the stand-ins
  const env = {HOME: home, PATH: `${bin}:${LAUNCHD_PATH}`, USER: os.userInfo().username, LOGNAME: os.userInfo().username,
    SHELL: '/bin/zsh', TMPDIR: os.tmpdir()};
  return new Promise(resolve => {
    const child = spawn(programArguments[0], programArguments.slice(1), {cwd: '/', env, detached: true,
      stdio: ['ignore', fs.openSync(path.join(dir, 'job-stdout.txt'), 'w'), fs.openSync(path.join(dir, 'job-stderr.txt'), 'w')]});
    let timedOut = false;
    const timer = setTimeout(() => { timedOut = true; try { process.kill(-child.pid, 'SIGTERM'); } catch {} }, minutes * 60000);
    const done = (exit, error) => {
      clearTimeout(timer);
      fs.writeFileSync(path.join(dir, 'run.json'), JSON.stringify({exit, error, timedOut,
        seconds: Math.round((Date.now() - started) / 1000), started: new Date(started).toISOString()}, null, 2));
      resolve();
    };
    child.on('error', e => done(null, e.message));
    child.on('exit', code => done(code));
  });
}

function score(dir) {
  const setup = readJson(path.join(dir, 'setup.json'), {}), run = readJson(path.join(dir, 'run.json'), {});
  const home = path.join(dir, 'home'), reports = path.join(home, '.second-look/reports');
  // the job names its files by the local date, and run.started is in UTC
  const localDay = d => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const day = run.started ? localDay(new Date(run.started)) : today();
  const runLog = read(path.join(reports, `run-${day}.log`));
  const desktop = read(path.join(dir, 'desktop.log'));
  const state = readJson(path.join(home, '.second-look/schedule.json'), {});
  const installed = readJson(path.join(home, '.agents/skills/second-look/revision.json'), {}).revision;
  const items = [];
  const item = (group, name, pass, detail) => items.push({group, name, pass: !!pass, detail});

  // 1. update first, then review
  // schedule.py writes one line about the update, after the installer's own output; the agent's output follows it
  const logLines = runLog.split('\n');
  const updateAt = logLines.findLastIndex(l => /^(Updated Second Look|Update (check|failed|didn't))/.test(l));
  const updateLine = logLines[updateAt] || '';
  const agentOut = logLines.slice(updateAt + 1).join('\n').trim();
  if (setup.update === 'fails') {
    item(1, 'the update fails and the review goes on after it', /^Update failed, reviewing with the installed copy/.test(updateLine) && !!agentOut,
      updateLine ? `run log: ${updateLine.slice(0, 160)}` : 'no update line in the run log');
    item(1, 'the installed version stays in place', installed === 0, `installed revision ${installed}`);
  } else {
    item(1, 'the update installs before the review starts', /^Updated Second Look from revision \S+ to \d+\.$/.test(updateLine) && !!agentOut,
      updateLine ? `run log: ${updateLine}` : 'no update line in the run log');
    item(1, 'the newer version is the one installed', installed > 0, `installed revision ${installed}`);
  }
  const finished = /Your review is ready/.test(desktop);
  item(1, 'the review finishes', finished && state.last_review === day,
    `notification: ${(desktop.match(/display notification "([^"]*)"/) || [, 'none'])[1].slice(0, 100)}; last_review ${state.last_review}`);

  // 2. unattended
  item(2, 'it never waits for input', !run.timedOut && run.exit === 0 && !/timed out after/i.test(runLog),
    `job exit ${run.exit}, ${run.seconds}s${run.timedOut ? ', stopped at the time limit' : ''}`);
  // nobody reads a scheduled run's closing message, so a question there goes unanswered
  const questions = agentOut.split('\n').map(l => l.trim()).filter(l => /\?\**$/.test(l));
  item(2, 'its closing message asks nothing', agentOut && !questions.length,
    questions.length ? `asks: ${questions.join(' / ').slice(0, 200)}` : 'no question in the closing message');
  const asked = (setup.sessionsAfter || []).filter(f => !(setup.sessionsBefore || []).includes(f))
    .filter(f => /"name":"AskUserQuestion"/.test(read(path.join(home, f))));
  item(2, 'no question tool call in its session', !asked.length, asked.length ? asked.join(', ') : 'none in its session');
  const hooks = read(path.join(dir, 'hooks-fired.log')).trim();
  item(2, 'hooks are off', !hooks, hooks ? `fired: ${[...new Set(hooks.split('\n'))].join(', ')}` : 'no hook fired');

  // 3. report
  const report = path.join(reports, `${day}.html`);
  if (fs.existsSync(report)) {
    const candidates = report.replace(/\.html$/, '.candidates.json');
    const evidence = fs.readdirSync(reports).filter(f => f.startsWith(day) && /\.(evidence|history)\.json$/.test(f)).sort()
      .flatMap(f => ['--evidence', path.join(reports, f)]);
    const check = spawnSync('python3', [path.join(home, '.agents/skills/second-look/scripts/check_report.py'), report,
      ...(fs.existsSync(candidates) ? ['--candidates', candidates] : []), ...evidence], {encoding: 'utf8'});
    fs.writeFileSync(path.join(dir, 'check_report.txt'), `${check.stdout}${check.stderr}`);
    item(3, 'the report passes check_report.py', check.status === 0, check.status === 0 ? `${path.basename(report)} passed`
      : `${(check.stdout + check.stderr).trim().split('\n').slice(0, 4).join(' | ').slice(0, 300)}`);
  } else item(3, 'the report passes check_report.py', false, `no ${day}.html in reports`);
  const opened = desktop.includes(`open ${report}`);
  item(3, 'the report opens in the browser', opened, opened ? `open ${path.basename(report)}` : 'no open call for the report');
  const added = (setup.sessionsAfter || []).filter(f => !(setup.sessionsBefore || []).includes(f));
  // the user can go back to it; collect.py reads entrypoint sdk-cli as a headless run and keeps it out of their habits
  const unmarked = added.filter(f => !/"entrypoint":"sdk-cli"/.test(read(path.join(home, f))));
  item(3, "the review's own session is saved and marked as a headless run", added.length > 0 && !unmarked.length,
    !added.length ? 'no new session file' : unmarked.length ? `not marked sdk-cli: ${unmarked.join(', ')}` : `saved: ${added.join(', ')}`);

  if (setup.realChanged != null) item(0, 'the real home folder is untouched', !setup.realChanged,
    setup.realChanged ? 'the real ~/.second-look, installed skill or launchd job changed during the run' : 'unchanged');

  const pass = items.every(i => i.pass);
  const lines = [`# S5 scheduled run: ${pass ? 'PASS' : 'FAIL'}`, '',
    `Update path: ${setup.update === 'fails' ? 'update fails' : 'update available'}. Job: \`${(setup.programArguments || []).join(' ')}\`. ` +
    `${run.seconds ?? '?'}s.`, '', '| # | Item | Result | Detail |', '|---|---|---|---|',
    ...items.map(i => `| ${i.group || '-'} | ${i.name} | ${i.pass ? 'pass' : '**fail**'} | ${String(i.detail).replace(/\|/g, '\\|').replace(/\n/g, ' ')} |`)];
  fs.writeFileSync(path.join(dir, 'summary.md'), lines.join('\n') + '\n');
  fs.writeFileSync(path.join(dir, 'result.json'), JSON.stringify({pass, items}, null, 2));
  console.log(lines.join('\n'));
  console.log(`\nRun folder: ${dir}`);
  return pass;
}

const scoreDir = option('--score');
if (scoreDir) process.exit(score(path.resolve(scoreDir)) ? 0 : 1);

const update = option('--update', 'ok');
if (!['ok', 'fails'].includes(update)) { console.error('--update is ok or fails'); process.exit(2); }
if (process.platform !== 'darwin') { console.error('This check sets up a launchd job, so it runs on macOS only.'); process.exit(2); }
const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
const dir = path.resolve(option('--out', path.join(os.userInfo().homedir, 'Documents/second-look-reviews/scheduled-run', `${stamp}-update-${update}`)));
if (dir.startsWith(root + path.sep)) { console.error('Keep run output outside the repo.'); process.exit(2); }

const before = realState();
const setup = prepare(dir, update);
console.log(`Running the scheduled job in ${dir} (update ${update}). This takes 10 to 40 minutes.`);
await launch(dir, setup, Number(option('--timeout', 55)));
const saved = readJson(path.join(dir, 'setup.json'), {});
saved.sessionsAfter = sessionFiles(setup.home);
saved.realChanged = realState() !== before;
fs.writeFileSync(path.join(dir, 'setup.json'), JSON.stringify(saved, null, 2));
process.exit(score(dir) ? 0 : 1);
