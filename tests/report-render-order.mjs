// The render check looks at a few reports at a time (tests/report-render-check.mjs). This holds it to two things:
// the verdicts and their order are the same as one at a time, and it is faster, so the 23 scenarios stay well
// under the check runner's time limit. No model, no network.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const template = fs.readFileSync(path.join(here, '../plugins/second-look/skills/second-look/report-template.html'), 'utf8');
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-render-order-'));
// four copies of the sample report; the third has a date in its tab title, which the check flags
const reports = ['a', 'b', 'c', 'd'].map(name => {
  const file = path.join(dir, `${name}.html`);
  fs.writeFileSync(file, name === 'c' ? template.replace(/<title>[^<]*<\/title>/, '<title>Second Look, Dec 24, 2026</title>') : template);
  return file;
});
const check = atOnce => {
  const start = Date.now();
  const r = spawnSync(process.execPath, [path.join(here, 'report-render-check.mjs'), ...reports],
    {encoding: 'utf8', env: {...process.env, SECOND_LOOK_RENDER_AT_ONCE: String(atOnce), SECOND_LOOK_QA_DIR: path.join(dir, `shots-${atOnce}`)}});
  return {status: r.status, seconds: (Date.now() - start) / 1000,
    lines: r.stdout.split('\n').filter(l => /^(PASS|FAIL) |^ {6}/.test(l)).map(l => l.replaceAll(`shots-${atOnce}`, 'shots')), out: r.stdout + r.stderr};
};

const one = check(1);
const four = check(4);
assert.equal(one.status, 1, one.out);
assert.equal(four.status, 1, four.out);
assert.deepEqual(four.lines.filter(l => /^(PASS|FAIL) /.test(l)).map(l => l.slice(0, 4) + ' ' + path.basename(l)),
  ['PASS a.html', 'PASS b.html', 'FAIL c.html', 'PASS d.html']);
assert.ok(four.lines.some(l => l.includes('tab title has a date')), four.out);
assert.deepEqual(four.lines, one.lines, 'the same verdicts, problems and screenshot counts, in the same order');
assert.ok(four.seconds < one.seconds * 0.85, `four at a time took ${four.seconds.toFixed(1)}s, one at a time ${one.seconds.toFixed(1)}s`);
fs.rmSync(dir, {recursive: true, force: true});
console.log(`render order test passed: four reports at a time give the same verdicts in the same order as one at a time, in ${four.seconds.toFixed(1)}s against ${one.seconds.toFixed(1)}s.`);
