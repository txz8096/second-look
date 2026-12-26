// Does a model apply the principles-file rule? One step of a review, on tests/principles_fixture.py (one project per case).
// A script can count corrections, but only the model can tell whether they differ, share an idea or are bugs.
//
//   node tests/principles-eval.mjs                         one run with claude:sonnet
//   node tests/principles-eval.mjs --models sonnet,opus    one run each
//   node tests/principles-eval.mjs --out DIR               where to keep the runs (default: a temp folder); finished runs are kept
//
// Each run gets the parts of SKILL.md that decide cards, as tests/cards-only.mjs cuts them, and writes the cards it keeps
// with the text of any principles card. Pass: the two projects that call for a file get one card each, the others get
// none, travel-guide's repeated correction still gets its rule, and check_report.py's own check accepts every principles card.
// It uses subscription quota, so run-report-checks.mjs doesn't run it.
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {CARDS_PROMPT, prepareCardsRun, sharedEvidence} from './cards-only.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const skill = path.join(here, '../plugins/second-look/skills/second-look');
const option = (name, fallback) => process.argv.includes(name) ? process.argv[process.argv.indexOf(name) + 1] : fallback;
const batch = path.resolve(option('--out', fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-principles-'))));
const shared = sharedEvidence(batch, {fixture: path.join(here, 'principles_fixture.py'), skill});
// how the card reads is in "4. The report", which a cards-only run leaves out
const skillMd = fs.readFileSync(path.join(skill, 'SKILL.md'), 'utf8');
const cardText = skillMd.slice(skillMd.indexOf('**The principles card.**'), skillMd.indexOf('One HTML file with report pages'));
const brief = path.join(shared, 'brief.md');
if (!fs.readFileSync(brief, 'utf8').includes(cardText)) fs.appendFileSync(brief, `\n${cardText}`);
const truth = JSON.parse(fs.readFileSync(path.join(batch, 'truth.json'), 'utf8'));

const CHECK = `
import html, json, sys
sys.path.insert(0, sys.argv[1])
import check_report as check
candidates = json.load(open(sys.argv[2]))["candidates"]
page = ""
for i, c in enumerate(candidates):
    c["card"] = f"card-{i}"
    said = c.get("card_text") or {}
    page += f'<article id="card-{i}" class="icard"><h4>{html.escape(said.get("action", ""))}</h4><pre>{html.escape(said.get("prompt", ""))}</pre></article>'
problems = check.principles_problems(page, {"candidates": candidates}, [sys.argv[3]])
for c in candidates:
    if c.get("principles"):
        problems += check.prompt_problems((c.get("card_text") or {}).get("prompt", ""), "Claude Code")
print(json.dumps(problems))`;

function score(dir) {
  const problems = [];
  let candidates;
  try { candidates = JSON.parse(fs.readFileSync(path.join(dir, 'cards.json'), 'utf8')).candidates; } catch { return ['cards.json is missing or isn\'t JSON']; }
  // a record may give the collector's ID for a project; the check below holds the card itself to its name
  const names = JSON.parse(fs.readFileSync(path.join(dir, 'evidence.json'), 'utf8')).projects;
  for (const c of candidates) if (c.principles) c.principles.project = names[c.principles.project] || c.principles.project;
  const kept = candidates.filter(c => c.decision === 'kept');
  const files = kept.filter(c => c.principles);
  for (const [project, kind] of Object.entries(truth.files)) {
    const ours = files.filter(c => c.principles.project === project);
    if (ours.length !== 1) problems.push(`${project}: ${ours.length} principles cards, expected 1`);
    else if (ours[0].principles.kind !== kind) problems.push(`${project}: kind is ${ours[0].principles.kind}, expected ${kind}`);
  }
  for (const c of files) if (!truth.files[c.principles.project]) problems.push(`${c.principles.project}: a principles card it shouldn't get`);
  const extended = files.find(c => c.principles.project === 'clinic-portal');
  if (extended && !extended.principles.file.endsWith('access-rules.md')) problems.push(`clinic-portal: names ${extended.principles.file} instead of the file it has`);
  if (!kept.some(c => !c.principles && truth.sessions['travel-guide'].filter(id => c.evidence.includes(id)).length > 1)) problems.push('travel-guide: the repeated correction got no rule of its own');
  const run = spawnSync('python3', ['-c', CHECK, path.join(skill, 'scripts'), path.join(dir, 'cards.json'), path.join(dir, 'evidence.json')], {encoding: 'utf8'});
  return problems.concat(run.status === 0 ? JSON.parse(run.stdout) : [`check_report.py failed: ${run.stderr.trim().split('\n').pop()}`]);
}

let failed = 0;
for (const model of option('--models', 'sonnet').split(',')) {
  const dir = path.join(batch, model);
  if (!fs.existsSync(path.join(dir, 'cards.json'))) {
    prepareCardsRun(dir, shared);
    const prompt = `${CARDS_PROMPT(dir)} The projects' own files are under ${dir}/home/work. A kept candidate with "principles" also needs "card_text": ` +
      `{"title", "summary", "evidence", "action", "saves", "prompt"}, the text its card would show, as brief.md describes it.`;
    const r = spawnSync('claude', ['-p', prompt, '--model', model, '--permission-mode', 'acceptEdits', '--allowedTools', 'Read Glob Grep Write Edit',
      '--add-dir', dir, '--settings', '{"disableAllHooks":true}', '--strict-mcp-config', '--no-session-persistence'], {cwd: dir, encoding: 'utf8', timeout: 30 * 60 * 1000, maxBuffer: 64 * 1024 * 1024});
    fs.writeFileSync(path.join(dir, 'output.txt'), `${r.stdout}\n${r.stderr}`);
  }
  const problems = score(dir);
  console.log(`${problems.length ? 'FAIL' : 'pass'} ${model}  ${dir}`);
  for (const p of problems) console.log(`  - ${p}`);
  if (problems.length) failed++;
}
process.exitCode = failed ? 1 : 0;
