// The template's own sample chart data, in the shape of a collector all-history run, for fill_report.py.
// Usage: node tests/sample-history.mjs OUT.json, or import sampleHistory() from another test.
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {runInNewContext} from 'node:vm';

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
  return {preflight, session_ids: {}, last_complete_week: out.end, cube: out.cube, scope, limits: out.limits};
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  fs.writeFileSync(process.argv[2], JSON.stringify(sampleHistory()) + '\n');
}
