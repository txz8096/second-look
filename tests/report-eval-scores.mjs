// The scores cross-platform-eval.mjs gives for how a run built its report (tests/eval-scores.mjs), on hand-made
// logs and on the sample report filled by fill_report.py. Needs Python and, for the prerender step, Chrome.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {buildScores, fill, offSample, rebuildScores, shape, skeleton, toolCalls} from './eval-scores.mjs';
import {sampleHistory} from './sample-history.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const scripts = path.join(here, '../plugins/second-look/skills/second-look/scripts');
const skillScripts = new Set(fs.readdirSync(scripts));
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-eval-scores-'));

// Claude Code's stream-json log: tool calls are tool_use parts of assistant messages; results don't count.
const claude = calls => calls.map(([name, input]) => ({type: 'assistant', message: {content: [{type: 'tool_use', name, input}]}}));
const claudeLog = [
  ...claude([['Read', {file_path: '/run/skill/SKILL.md'}], ['Bash', {command: 'sed -n 1,80p skill/report-template.html'}],
    ['Bash', {command: 'python3 skill/scripts/fill_report.py r.content.json --candidates c.json --out r.html'}]]),
  {type: 'user', message: {content: [{type: 'tool_result', content: 'report-template.html is the only source'}]}},
];
const calls = toolCalls('claude', claudeLog);
assert.deepEqual(calls.map(c => c.kind), ['read', 'shell', 'shell']);
assert.deepEqual(buildScores(calls, {skillScripts}), {templateReads: 1, ownComposeScript: false},
  'reading the template with sed is a read, and running the skill\'s own scripts is no script of the model\'s');

// A heredoc that reads the template is the model's own compose script.
assert.equal(buildScores(toolCalls('claude', claude([['Bash', {command: "python3 - <<'E'\nt = open('report-template.html').read()\nE"}]])),
  {skillScripts}).ownComposeScript, true);
// So is a script file the model wrote that writes an .html file, whether it was written with Write or found on disk.
assert.equal(buildScores(toolCalls('claude', claude([['Write', {file_path: '/tmp/build.py',
  content: "open('reports/2026-12-06.html', 'w').write(html)"}]])), {skillScripts}).ownComposeScript, true);
fs.writeFileSync(path.join(work, 'compose.mjs'), "fs.writeFileSync('out.html', page)");
assert.equal(buildScores([{kind: 'shell', text: 'node compose.mjs'}], {roots: [work], skillScripts}).ownComposeScript, true);
// Nor is editing the content file and running fill_report.py, the route SKILL.md gives.
assert.equal(buildScores([{kind: 'shell', text: "python3 - <<'E'\np = 'r.content.json'\nopen(p, 'w').write(open(p).read().replace('a', 'b'))\nE\n"
  + 'python3 skill/scripts/fill_report.py r.content.json --candidates c.json --out reports/2026-12-07.html'}], {skillScripts}).ownComposeScript, false);
// A helper that only reads JSON is not.
assert.equal(buildScores([{kind: 'shell', text: "python3 - <<'E'\nimport json; print(json.load(open('w.json')))\nE"}],
  {skillScripts}).ownComposeScript, false);

// Codex's --json log: commands and file changes arrive as items; item.started repeats item.completed.
const codexLog = [
  {type: 'item.started', item: {type: 'command_execution', command: "cat skill/report-template.html"}},
  {type: 'item.completed', item: {type: 'command_execution', command: "/bin/zsh -lc 'cat skill/report-template.html'"}},
  {type: 'item.completed', item: {type: 'file_change', changes: [{path: path.join(work, 'compose.mjs'), kind: 'add'}]}},
  {type: 'item.completed', item: {type: 'agent_message', text: 'Done.'}},
];
assert.deepEqual(buildScores(toolCalls('codex', codexLog), {skillScripts}), {templateReads: 1, ownComposeScript: true},
  'Codex logs don\'t keep a written file\'s text, so it is read from disk');
assert.equal(toolCalls('cursor', []), null, 'an app whose log isn\'t read gives no log scores');

// A shape keeps structure and drops words, attribute values and repeated rows.
const card = (title, rows) => `<article id="p-${title}" class="icard"><div class="ic-head"><h3>${title}</h3></div>
  <p class="ic-summary">Words</p><div class="tbl"><table><thead><tr><th>A</th><th>B</th></tr></thead><tbody>${'<tr><td>1</td><td>2</td></tr>'.repeat(rows)}</tbody></table></div></article>`;
assert.equal(shape(card('one', 1)), shape(card('two', 5)));
assert.equal(shape(card('one', 1)), 'article.icard div.ic-head h3 p.ic-summary div.tbl table thead tbody');
const sampleParts = skeleton(`<main>${card('a', 1)}<table class="stack"><thead><tr><th>x</th></tr></thead><tbody></tbody></table></main>`);
assert.equal(sampleParts.cards.length, 1);
assert.equal(sampleParts.tables.length, 1, 'a table inside a card belongs to the card');
assert.equal(offSample(skeleton(card('b', 3)), sampleParts), 0);
assert.equal(offSample(skeleton(card('b', 3).replace('<p class="ic-summary">Words</p>', '<p>Words</p>')), sampleParts), 1,
  'a paragraph with no class is markup the sample never uses');
assert.equal(offSample(skeleton(card('b', 3).replace('<div class="tbl">', '<p class="ic-summary">More</p><div class="tbl">')), sampleParts), 0,
  'the sample\'s own parts in another order or number are no new markup');

// contentFile and rebuilds, on the sample report filled the way a review saves it.
const home = path.join(work, 'home'), reports = path.join(home, '.second-look/reports');
fs.mkdirSync(reports, {recursive: true});
const at = suffix => path.join(reports, `2026-11-29.${suffix}`);
fs.copyFileSync(path.join(here, 'fixtures/sample-report.content.json'), at('content.json'));
fs.copyFileSync(path.join(here, 'fixtures/sample-candidates.json'), at('candidates.json'));
fs.copyFileSync(path.join(here, 'fixtures/sample-collector.json'), at('evidence.json'));
fs.writeFileSync(at('history.json'), JSON.stringify(sampleHistory()));
const fillScript = path.join(scripts, 'fill_report.py');
fill({fillScript, content: at('content.json'), candidates: at('candidates.json'), evidence: [at('evidence.json'), at('history.json')], out: at('html'), home});
assert.ok(fs.existsSync(at('html')), 'fill_report.py wrote the sample report');
const rebuild = () => rebuildScores({report: at('html'), candidates: at('candidates.json'), fillScript, home, work: path.join(work, 'rebuild')});
assert.deepEqual(rebuild(), {contentFile: true, rebuilds: true}, `the same content file gives the same report, prerender included:\n${fs.readFileSync(path.join(work, 'rebuild.txt'), 'utf8')}`);
fs.writeFileSync(at('html'), fs.readFileSync(at('html'), 'utf8').replace('</h3>', ' (edited)</h3>'));
assert.deepEqual(rebuild(), {contentFile: true, rebuilds: false}, 'a report edited after the fill no longer rebuilds');
fs.rmSync(at('content.json'));
assert.deepEqual(rebuild(), {contentFile: false});

console.log('Eval scores: all checks passed.');
