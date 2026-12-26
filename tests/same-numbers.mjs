// "Same evidence, same numbers" (AGENTS.md) in one place: how two reports' numbers are compared, and the
// acceptance gate (scenario S3) that fails an eval batch when two apps reviewing the same history disagree.
// report-compare.mjs compares reports with it; cross-platform-eval.mjs runs the gate on every batch with runs
// from two apps. report-same-numbers.mjs tests the gate.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

export const SOURCE_NAMES = {claude_ai: 'claude.ai', claude_code: 'Claude Code', codex: 'Codex', cursor: 'Grok Build',
  antigravity: 'Antigravity', chatgpt: 'ChatGPT', gemini_web: 'Gemini'};
// evidence fields that describe the run, not the history
const RUN_FIELDS = new Set(['generated', 'note', 'session_ids', 'label_samples', 'rework_samples', 'unchecked_samples', 'installed_skills',
  'unused_skills_this_window', 'context_files', 'projects', 'scope', 'limits', 'preflight']);
// limits fields that depend on when this app last ran a review
const REVIEW_FIELDS = new Set(['since_review', 'review_from']);

// ---------- reading a report ----------

export function constant(html, name, file) {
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

export function readReport(file) {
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

export function compareData(a, b) {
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
// ---------- the S3 gate: two apps, the same synthetic history ----------

// The planted-pattern line: the two apps share at least 8 of the 11 planted patterns. A batch that plants fewer
// (cross-platform-eval.mjs --plant) needs the same share, rounded up.
export const PATTERN_LINE = {need: 8, of: 11};
export const sharedNeeded = (total, line = PATTERN_LINE) => Math.ceil(line.need * total / line.of);

export async function launchChrome() {
  const {chromium} = await import(process.env.SECOND_LOOK_PLAYWRIGHT
    ? pathToFileURL(path.join(process.env.SECOND_LOOK_PLAYWRIGHT, 'index.mjs')).href : 'playwright');
  return chromium.launch({
    executablePath: process.env.SECOND_LOOK_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true});
}

// Runs in the browser. The labels Habits & usage puts on the numbers the scripts compute: defined terms, table
// headers and chart titles, without their tooltips. The template writes them in GLOSSARY.md's words, so they
// differ between two reports only when a run wrote its own markup or edited its copy of the skill.
function pageLabels() {
  const own = el => {
    const copy = el.cloneNode(true);
    copy.querySelectorAll('.term-card, [role="tooltip"]').forEach(x => x.remove());
    return copy.textContent.replace(/\s+/g, ' ').trim();
  };
  const page = document.getElementById('part-1');
  return page ? [...page.querySelectorAll('.term, thead th, h3, h4')].map(own).filter(Boolean) : [];
}

export async function readLabels(browser, file) {
  const page = await browser.newPage();
  await page.route(/^https?:/, r => r.abort());
  await page.goto(pathToFileURL(file).href);
  const labels = await page.evaluate(pageLabels);
  await page.close();
  return labels;
}

// Labels one list has more often than the other, as "label" (n vs m).
export function labelDiff(la, lb) {
  const count = list => list.reduce((m, x) => m.set(x, (m.get(x) || 0) + 1), new Map());
  const ca = count(la), cb = count(lb);
  return [...new Set([...ca.keys(), ...cb.keys()])].filter(k => (ca.get(k) || 0) !== (cb.get(k) || 0))
    .map(k => `"${k}" ${ca.get(k) || 0} vs ${cb.get(k) || 0} times`);
}

// The planted patterns an app found: those more than half of its runs kept.
export function patternsFound(runs) {
  const scored = runs.filter(r => r.planted);
  const names = [...new Set(scored.flatMap(r => Object.keys(r.planted)))];
  return new Set(names.filter(n => scored.filter(r => r.planted[n] === 'found').length > scored.length / 2));
}

// The S3 pass line, for runs of two or more apps on the same history. Each run is {app, run, report, planted,
// dryRun}: report is the saved report's path, planted what cross-platform-eval.mjs scored for each planted pattern.
// Fails on any number the scripts compute that differs between two apps' reports, on a source or limits block one
// report lists and the other leaves out (that report doesn't say what it covers), on a number label that differs,
// and when two apps share fewer planted patterns than the line. A source the apps read differently is a note: the
// report says what it covers. Runs of one app are never compared with each other here.
export async function sameNumbersGate(runs, {line = PATTERN_LINE, labelsOf} = {}) {
  const apps = [...new Set(runs.map(r => r.app))];
  const out = {judged: apps.length >= 2, apps, failures: [], coverage: [], notes: [], patterns: []};
  if (!out.judged) { out.notes.push(`Needs runs from two apps; this batch has ${apps.join(', ') || 'none'}.`); return out; }
  const of = app => runs.filter(r => r.app === app);
  const name = r => `${r.app} ${r.run}`;

  const reports = new Map();
  for (const r of runs) {
    if (!r.report) continue;
    try { reports.set(r, readReport(r.report)); } catch (e) { out.failures.push(`${name(r)}: the report can't be read: ${e.message}`); }
  }
  for (const app of apps) if (!of(app).some(r => reports.has(r))) out.failures.push(`${app}: no run left a report, so its numbers can't be compared`);

  let browser;
  const labels = new Map();
  if (!labelsOf) labelsOf = async file => readLabels(browser ||= await launchChrome(), file);
  try {
    for (const r of reports.keys()) labels.set(r, await labelsOf(r.report));
  } finally {
    await browser?.close();
  }

  for (let i = 0; i < apps.length; i++) for (let j = i + 1; j < apps.length; j++) {
    for (const a of of(apps[i]).filter(r => reports.has(r))) for (const b of of(apps[j]).filter(r => reports.has(r))) {
      const pair = `${name(a)} vs ${name(b)}`;
      const {mismatch, coverage, compared} = compareData(reports.get(a), reports.get(b));
      for (const m of mismatch) out.failures.push(`${pair}: ${m}`);
      // limits come from Claude Code and Codex logs: missing from one report while both read those logs
      const logsBoth = compared.some(n => n === 'Claude Code' || n === 'Codex');
      for (const c of coverage) {
        const silent = c.match(/\bin the (first|second) report only/);
        if (silent && (!c.startsWith('limits') || logsBoth)) out.failures.push(`${pair}: ${c.replace(silent[0], `in the ${silent[1] === 'first' ? a.app : b.app} report only`)}, so the other report doesn't say what it covers`);
        else out.coverage.push(`${pair}: ${c}`);
      }
      for (const d of labelDiff(labels.get(a), labels.get(b))) out.failures.push(`${pair}: number label ${d}`);
    }
  }

  if (runs.every(r => r.dryRun)) {
    out.notes.push('Dry run: the sample report stands in for every run, so planted patterns aren\'t judged.');
  } else {
    for (let i = 0; i < apps.length; i++) for (let j = i + 1; j < apps.length; j++) {
      const [A, B] = [apps[i], apps[j]];
      const total = Math.max(0, ...of(A).concat(of(B)).map(r => Object.keys(r.planted || {}).length));
      if (!total) { out.failures.push(`planted patterns: no candidate record from ${A} or ${B} to score`); continue; }
      const fa = patternsFound(of(A)), fb = patternsFound(of(B));
      const shared = [...fa].filter(p => fb.has(p)), need = sharedNeeded(total, line);
      out.patterns.push({apps: [A, B], shared, need, total, only: {[A]: [...fa].filter(p => !fb.has(p)), [B]: [...fb].filter(p => !fa.has(p))}});
      if (shared.length < need) {
        const only = (app, list) => list.length ? ` Only ${app}: ${list.join(', ')}.` : '';
        out.failures.push(`planted patterns: ${A} and ${B} share ${shared.length} of ${total} (${shared.join(', ') || 'none'}); the line is ${need}.` +
          only(A, [...fa].filter(p => !fb.has(p))) + only(B, [...fb].filter(p => !fa.has(p))));
      }
    }
  }
  out.coverage = [...new Set(out.coverage)];
  out.passed = out.failures.length === 0;
  return out;
}
