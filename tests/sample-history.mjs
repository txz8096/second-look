// The template's own sample chart data, in the shape of a collector all-history run, for fill_report.py.
// Usage: node tests/sample-history.mjs OUT.json, or import sampleHistory() from another test.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {runInNewContext} from 'node:vm';

const SCRIPTS = fileURLToPath(new URL('../plugins/second-look/skills/second-look/scripts', import.meta.url));
const src = fs.readFileSync(new URL('../plugins/second-look/skills/second-look/report-template.html', import.meta.url), 'utf8');
const slot = re => { const m = src.match(re); if (!m) throw new Error(`report template slot missing: ${re}`); return m[1]; };

export function sampleHistory() {
  const code = [slot(/(const END = "[^"]+";)/), slot(/(const SOURCES = [^\n]+;)/), slot(/(const CATS = [^\n]+;)/), slot(/(const BUILD = [^\n]+;)/),
    slot(/(function sampleCube\(\) \{[\s\S]*?\n  \})\n\n  \/\/ the template's sample limits/),
    slot(/(function sampleLimits\(\) \{[\s\S]*?\n  \})\n/),
    '({cube: sampleCube(), limits: sampleLimits(), end: END})'].join('\n');
  const out = runInNewContext(code);
  const scope = JSON.parse(slot(/const SCOPE = (\{[\s\S]*?\});/));
  const first = out.cube.reduce((a, r) => r.week < a ? r.week : a, out.end);
  const preflight = {status: 'ready', from: first, to: '2026-11-29', all_history: true};
  return {preflight, session_ids: {}, last_complete_week: out.end, cube: out.cube, scope, limits: out.limits,
    since_last_report: sinceLastReport(out.cube, '2026-11-16', '2026-11-29')};
}

// The collector's own "since your last report" numbers for a cube: the one implementation, so tests never keep a second one.
// reviewFrom null is a first review.
export function sinceLastReport(cube, reviewFrom, today) {
  const code = 'import datetime, json, sys; sys.path.insert(0, sys.argv[1]); import collect; ' +
    'args = json.load(sys.stdin); print(json.dumps(collect.since_last_report(args["cube"], args["from"], datetime.date.fromisoformat(args["today"]))))';
  // a minute is far more than this needs: a stall fails here by name, not as a silent hang in whichever check called it
  return JSON.parse(execFileSync('python3', ['-c', code, SCRIPTS], {input: JSON.stringify({cube, from: reviewFrom, today}), encoding: 'utf8',
    maxBuffer: 1 << 28, timeout: 60000}));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  fs.writeFileSync(process.argv[2], JSON.stringify(sampleHistory()) + '\n');
}
