// How a review run built its report, for cross-platform-eval.mjs: from the run's log and the files it saved.
// report-eval-scores.mjs tests these on hand-made logs and reports.
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const TEMPLATE = /report-template/;
const CODE_FILE = /\.(py|mjs|cjs|js|sh|rb|pl)$/;
// code given on the command line or in a heredoc, rather than in a script file
const INLINE = /\b(?:python3?|node|ruby|perl)\b[^\n]*?(?:<<|\s-[ce]\s)|<<-?\s*['"]?\w+/;
const RUNS_FILE = /\b(?:python3?|node)\s+(?:-\S+\s+)*['"]?([^\s'"|;&<>]+\.(?:py|mjs|cjs|js))/g;
const WRITES = /\.write\(|write_text|writeFileSync|open\([^)]*,\s*['"][wa]/;

const readText = file => { try { return fs.readFileSync(file, 'utf8'); } catch { return null; } };

// Each tool call as {kind: shell | write | read, text, file}. null when the app's log can't be read this way.
export function toolCalls(platform, events) {
  if (platform === 'claude') {
    return events.filter(e => e.type === 'assistant').flatMap(e => e.message?.content || [])
      .filter(c => c.type === 'tool_use').map(({name, input = {}}) => {
        if (name === 'Bash') return {kind: 'shell', text: input.command || ''};
        if (/^(Write|Edit|MultiEdit|NotebookEdit)$/.test(name)) {
          return {kind: 'write', file: input.file_path, text: [input.file_path, input.content, input.new_string,
            ...(input.edits || []).map(e => e.new_string)].filter(Boolean).join('\n')};
        }
        return {kind: 'read', text: [input.file_path, input.path, input.pattern, input.glob].filter(Boolean).join(' ')};
      });
  }
  if (platform === 'codex') {
    // item.started repeats the command of the item.completed that follows, so only completed items count
    return events.filter(e => e.type === 'item.completed' && e.item).flatMap(({item}) =>
      item.type === 'command_execution' ? [{kind: 'shell', text: item.command || ''}]
        : item.type === 'file_change' ? (item.changes || []).map(c => ({kind: 'write', file: c.path, text: c.path || ''}))
          : []);
  }
  return null;
}

// templateReads: tool calls that name report-template.html, 0 once the review builds its report with fill_report.py.
// ownComposeScript: whether the model wrote its own script (a file, a heredoc or code on the command line) that reads
// the template or writes an .html file. A script is often written in parts and run several times, so this is yes or
// no rather than a count.
// Codex logs don't keep what a written file says, so a script file is also read from disk under `roots`.
export function buildScores(calls, {roots = [], skillScripts = new Set()} = {}) {
  if (!calls) return {};
  // an .html write is a line that names an .html file and writes: editing the content file and then running
  // fill_report.py --out report.html is the intended route, not a script of its own
  const builds = t => TEMPLATE.test(t) || t.split('\n').some(line => /\.html\b/.test(line) && WRITES.test(line));
  const fromDisk = f => {
    for (const p of path.isAbsolute(f) ? [f] : roots.map(r => path.resolve(r, f))) {
      const t = readText(p);
      if (t != null) return t;
    }
    return '';
  };
  const own = new Set();
  calls.forEach((c, i) => {
    if (c.kind === 'write' && c.file && CODE_FILE.test(c.file) && !skillScripts.has(path.basename(c.file))) {
      if (builds(c.text) || builds(fromDisk(c.file))) own.add(path.basename(c.file));
    }
    if (c.kind !== 'shell') return;
    if (INLINE.test(c.text) && builds(c.text)) own.add(`inline ${i}`);
    for (const [, file] of c.text.matchAll(RUNS_FILE)) {
      if (!skillScripts.has(path.basename(file)) && builds(fromDisk(file))) own.add(path.basename(file));
    }
  });
  return {templateReads: calls.filter(c => TEMPLATE.test(c.text)).length, ownComposeScript: own.size > 0};
}

// A part's structure without its words: block elements with their first class, in order, repeats folded.
const BLOCK = new Set(['article', 'section', 'div', 'p', 'h3', 'h4', 'details', 'summary', 'blockquote', 'pre', 'table',
  'thead', 'tbody', 'ul', 'ol', 'button']);
export function shape(fragment) {
  const out = [];
  for (const [, close, tag, attrs] of fragment.matchAll(/<(\/?)([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>/g)) {
    const t = tag.toLowerCase();
    if (close || !BLOCK.has(t)) continue;
    const cls = attrs.match(/\bclass="\s*([^"\s]+)/)?.[1];
    const token = cls ? `${t}.${cls}` : t;
    if (out.at(-1) !== token) out.push(token);
  }
  return out.join(' ');
}
const hash = text => createHash('sha1').update(text).digest('hex').slice(0, 6);

// The cards, and the tables outside them, each as {id, shape}.
export function skeleton(html) {
  const cards = [...html.matchAll(/<article\b[^>]*\bclass="[^"]*\bicard\b[^"]*"[^>]*>[\s\S]*?<\/article>/g)].map(m => m[0]);
  const rest = cards.reduce((h, c) => h.replace(c, ''), html);
  const tables = [...rest.matchAll(/<table\b[\s\S]*?<\/table>/g)].map(m => m[0]);
  const parts = list => list.map(f => { const s = shape(f); return {id: hash(s), shape: s}; });
  return {cards: parts(cards), tables: parts(tables)};
}

// Cards and tables that use an element or class found in no card or table of the sample report: parts a model
// wrote its own markup for. fill_report.py only reuses the template's parts, though it may combine them in ways the
// sample doesn't (a quote and a comparison table in one card), so whole shapes are shown, not counted.
export function offSample(run, sample) {
  const known = new Set([...sample.cards, ...sample.tables].flatMap(p => p.shape.split(' ')));
  return [...run.cards, ...run.tables].filter(p => p.shape.split(' ').some(t => !known.has(t))).length;
}

// Fill a content file the way a review does, with the last steps (menu, prerender, design check), next to copies
// of the other dated reports so the menu comes out the same. The schedule comes from the run's home folder, never
// the real one: schedule.py reads HOME, so only that lookup gets the run's home (the browser prerender opens keeps
// the real one, since Chrome asks for keychain access under a home folder it doesn't know).
export function fill({fillScript, content, candidates, evidence, out, home, siblings = []}) {
  fs.mkdirSync(path.dirname(out), {recursive: true});
  for (const s of siblings) if (path.basename(s) !== path.basename(out)) fs.copyFileSync(s, path.join(path.dirname(out), path.basename(s)));
  const status = spawnSync('python3', ['-c', 'import json, sys; sys.path.insert(0, sys.argv[1]); import schedule; '
    + 'print(json.dumps(schedule.status(schedule.load())))', path.dirname(fillScript)],
  {encoding: 'utf8', env: {...process.env, HOME: home}});
  if (status.status !== 0) return status;
  const schedule = `${out}.schedule.json`;
  fs.writeFileSync(schedule, status.stdout);
  const args = [fillScript, content, '--candidates', candidates, '--out', out, '--schedule', schedule, ...evidence.flatMap(e => ['--evidence', e])];
  return spawnSync('python3', args, {encoding: 'utf8'});
}

// contentFile: the run saved <report name>.content.json next to the report. rebuilds: filling that file again
// gives the saved report byte for byte, so nothing edited the report after fill_report.py wrote it.
export function rebuildScores({report, candidates, fillScript, home, work}) {
  const content = report.replace(/\.html$/, '.content.json');
  if (!fs.existsSync(content)) return {contentFile: false};
  if (!candidates) return {contentFile: true, rebuilds: false};
  const folder = path.dirname(report), name = path.basename(report, '.html');
  const evidence = ['evidence', 'history'].map(k => path.join(folder, `${name}.${k}.json`)).filter(f => fs.existsSync(f));
  const siblings = fs.readdirSync(folder).filter(f => /^\d{4}-\d{2}-\d{2}\.html$/.test(f)).map(f => path.join(folder, f));
  fs.rmSync(work, {recursive: true, force: true});
  const out = path.join(work, path.basename(report));
  const run = fill({fillScript, content, candidates, evidence, out, home, siblings});
  fs.writeFileSync(`${work}.txt`, `${run.stdout || ''}${run.stderr || ''}`);
  return {contentFile: true, rebuilds: fs.existsSync(out) && readText(out) === readText(report)};
}
