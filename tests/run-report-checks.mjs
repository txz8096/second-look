// Runs every tests/report-*.mjs that needs no local service, one after another, and times each.
// A check that runs past its time limit is stopped and fails, so a slow check shows up here
// before it slows every fix session. Usage: node tests/run-report-checks.mjs [seconds per check, default 180]
import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
// tests point this at a folder of their own checks
const dir = process.env.SECOND_LOOK_CHECKS_DIR || here;
const NEEDS_SERVICE = new Set(['report-feedback.mjs']);
const limit = Number(process.argv[2] || 180);
const checks = fs.readdirSync(dir).filter(f => /^report-.*\.mjs$/.test(f) && !NEEDS_SERVICE.has(f)).sort();

// Playwright starts Chrome in a process group of its own, and a Chrome with pages open keeps running after
// its check is killed. A check may also start Chrome from a script it runs. So freeze the check's group (it can
// start nothing more), find everything below it, then kill its group and the group of each process found.
const below = pid => {
  const kids = spawnSync('pgrep', ['-P', String(pid)], {encoding: 'utf8'}).stdout.split(/\s+/).filter(Boolean).map(Number);
  return kids.flatMap(k => [k, ...below(k)]);
};
const stop = pid => {
  try { process.kill(-pid, 'SIGSTOP'); } catch {}
  const found = process.platform === 'win32' ? [] : below(pid);
  for (const group of [pid, ...found]) { try { process.kill(-group, 'SIGKILL'); } catch {} }
};

const run = file => new Promise(resolve => {
  const start = Date.now();
  // its own process group, so a timeout stops everything the check started in that group
  const child = spawn(process.execPath, [path.join(dir, file)], {detached: true, stdio: ['ignore', 'pipe', 'pipe']});
  let out = '';
  child.stdout.on('data', d => { out += d; });
  child.stderr.on('data', d => { out += d; });
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; stop(child.pid); }, limit * 1000);
  child.on('close', code => {
    clearTimeout(timer);
    resolve({file, code, timedOut, seconds: (Date.now() - start) / 1000, out});
  });
});

let failed = 0;
for (const file of checks) {
  const r = await run(file);
  const status = r.timedOut ? `TIMEOUT after ${limit}s` : r.code === 0 ? 'pass' : `FAIL (exit ${r.code})`;
  console.log(`${file.padEnd(26)} ${r.seconds.toFixed(1).padStart(6)}s  ${status}`);
  if (r.timedOut || r.code !== 0) { failed++; console.log(r.out.trim().split('\n').slice(-20).map(l => '    ' + l).join('\n')); }
}
console.log(failed ? `${failed} of ${checks.length} checks failed (skipped: ${[...NEEDS_SERVICE].join(', ')})` : `All ${checks.length} checks passed (skipped: ${[...NEEDS_SERVICE].join(', ')})`);
process.exitCode = failed ? 1 : 0;
