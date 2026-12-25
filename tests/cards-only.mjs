// The eval's cards-only mode (cross-platform-eval.mjs --cards-only, MEL-242): one step of a review, choosing the
// recommendation cards, for an app whose quota can't pay for a whole review. A full review reads SKILL.md (about
// 190 KB) on every step and builds the report: 4 to 8 million input tokens a run on the small fixture, measured on
// 2026-12-24. The card gate (same-cards.mjs) needs only which cards a run kept and the apps each names.
//
// What a cards-only run gets, the same files for every run of a batch:
//   - evidence.json and history.json: the collector's two runs, made once for the batch
//   - rows.json: what select_cards.py printed for them
//   - routines.txt: what routines.py printed for the all-history run, every part
//   - brief.md: the parts of SKILL.md that decide cards, cut out by their headings, in the skill's own words
//   - home/: the synthetic history, to open the sessions it cites
// and what it writes: cards.json, the candidates of a candidate record, with `apps` on each kept one.
//
// What it doesn't show: that a whole review in that app keeps the same cards. The model never reads the rest of
// SKILL.md, builds no report, and the project retro card is left out. It shows whether two
// models, given the same numbers and the same card rules, keep the same cards and name the same apps.
import {spawnSync} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

// The parts of SKILL.md that decide cards: whole sections by heading, and two stretches of "4. The report" from
// their first words to the line before `until`. A heading or marker that is gone throws, so a renamed section
// fails the test instead of quietly shrinking the brief.
const SECTIONS = ['## 2. Habit evidence', '## Saving time and usage', '## 3. Repeat work', '## Cards the numbers decide'];
const STRETCHES = [
  {title: 'The candidate record', from: 'After the evidence passes, before writing the report, write the candidate record', until: '`review.window` is the collector'},
  {title: 'Choosing the cards', from: '**Choose the cards before you write them.**', until: '**Keep your skills current**'},
];

export function cardsBrief(skillMd) {
  const lines = skillMd.split('\n');
  const level = line => /^(#{1,6}) /.exec(line)?.[1].length || 0;
  const parts = [];
  for (const heading of SECTIONS) {
    const start = lines.indexOf(heading);
    if (start < 0) throw new Error(`SKILL.md has no "${heading}" section; update SECTIONS in tests/cards-only.mjs`);
    // through its sub-sections, up to the next heading of the same or a higher level. "3. Repeat work" keeps
    // "Suggested routines": without it a run drops every request on a rhythm as "for the routines card, not here"
    // (three Claude Code runs did, on 2026-12-24).
    let end = start + 1;
    while (end < lines.length && !(level(lines[end]) && level(lines[end]) <= level(heading))) end++;
    parts.push(lines.slice(start, end).join('\n').trim());
  }
  for (const {title, from, until} of STRETCHES) {
    const start = lines.findIndex(l => l.startsWith(from));
    const end = lines.findIndex((l, i) => i > start && l.startsWith(until));
    if (start < 0 || end < 0) throw new Error(`SKILL.md has no "${title}" stretch (${start < 0 ? from : until}); update STRETCHES in tests/cards-only.mjs`);
    parts.push(`## ${title}\n\n${lines.slice(start, end).join('\n').trim()}`);
  }
  return `# Choosing the recommendation cards\n\nCopied from Second Look's SKILL.md: the parts that decide which recommendation cards a review keeps. ` +
    `Where a part points at another section, a script or the report, and that isn't here, leave it.\n\n${parts.join('\n\n')}\n`;
}

export const CARDS_PROMPT = dir =>
  `This tests one step of a Second Look review: choosing the recommendation cards. Build no report. Nobody is ` +
  `watching this run, so don't ask questions. Everything is in ${dir}. Read brief.md first, all of it: it holds the ` +
  `review's rules for this step, copied from the skill. evidence.json is the collector's review-window run, ` +
  `history.json its all-history run, rows.json is what select_cards.py printed for them and routines.txt is what ` +
  `routines.py printed, every part, so don't run a script. ` +
  `rows.json already holds what the script took from history.json: open history.json only for a number brief.md asks for. ` +
  `The sessions are under ${dir}/home/.claude/projects and ${dir}/home/.codex/sessions; open the ones you cite. ` +
  `This is a first review. Decide the recommendation candidates for briefing, verification, context, corrections, ` +
  `repeat work (the routines card and goals to retry included), usage and delegation, by the rules in brief.md. ` +
  `Leave out the report, the profile, skills and the project retro. Write ${dir}/cards.json as {"candidates": [...]}, each candidate ` +
  `with the fields brief.md gives a candidate (id, area, pattern, evidence, decision, reason, already_done, and line ` +
  `for a row from rows.json), every candidate you considered, kept or dropped. Every kept candidate also needs "apps": ` +
  `the apps its card would name, each one of "Claude Code" or "Codex"; a kept candidate without it can't be scored. Write no other file, and never read or write ` +
  `.claude, .codex, .agents or .second-look in the real home folder.`;

// The files every run of a batch shares, made once in <batch>/shared: the history, both collector runs, the
// script's rows and the brief. Returns the folder.
export function sharedEvidence(batch, {fixture, skill, fixtureArgs = []}) {
  const shared = path.join(batch, 'shared');
  if (fs.existsSync(path.join(shared, 'brief.md'))) return shared;
  fs.rmSync(shared, {recursive: true, force: true});
  fs.mkdirSync(shared, {recursive: true});
  const run = (argv, what) => {
    const r = spawnSync('python3', argv, {encoding: 'utf8', maxBuffer: 64 * 1024 * 1024});
    if (r.status !== 0) throw new Error(`${what} failed: ${r.stderr}`);
    return r.stdout;
  };
  const home = path.join(shared, 'home'), at = name => path.join(shared, name);
  run([fixture, home, '--truth', path.join(batch, 'truth.json'), ...fixtureArgs], 'the fixture');
  const collect = path.join(skill, 'scripts/collect.py');
  run([collect, '--first-review', '--home', home, '--out', at('evidence.json')], 'the review-window collector run');
  run([collect, '--all-history', '--trend', '--home', home, '--out', at('history.json')], 'the all-history collector run');
  fs.writeFileSync(at('rows.json'), run([path.join(skill, 'scripts/select_cards.py'), '--evidence', at('evidence.json'), '--evidence', at('history.json')], 'select_cards.py'));
  // routines.py prints a long list in parts, each naming the next: save them all as one file
  let routines = '';
  for (let part = 1; part <= 50; part++) {
    const text = run([path.join(skill, 'scripts/routines.py'), '--collector', at('history.json'), ...(part > 1 ? ['--part', String(part)] : [])], 'routines.py');
    routines += text;
    if (!text.includes(`--part ${part + 1}`)) break;
  }
  fs.writeFileSync(at('routines.txt'), routines);
  fs.writeFileSync(at('brief.md'), cardsBrief(fs.readFileSync(path.join(skill, 'SKILL.md'), 'utf8')));
  return shared;
}

// One run's folder: a copy of the shared files, so a run that edits one can't change what the next run reads.
export function prepareCardsRun(dir, shared) {
  fs.rmSync(dir, {recursive: true, force: true});
  fs.mkdirSync(dir, {recursive: true});
  for (const name of ['home', 'evidence.json', 'history.json', 'rows.json', 'routines.txt', 'brief.md']) fs.cpSync(path.join(shared, name), path.join(dir, name), {recursive: true, preserveTimestamps: true});
}

// cards.json as a candidate record the card gate can read: with no report, each kept candidate is its own card
// and names the apps it lists. Returns {record, apps}, or null when the file is missing or isn't the shape asked for.
export function readCards(file) {
  let record;
  try { record = JSON.parse(fs.readFileSync(file, 'utf8')); } catch { return null; }
  if (Array.isArray(record)) record = {candidates: record};
  if (!record || !Array.isArray(record.candidates)) return null;
  const apps = {};
  record.candidates.forEach((c, i) => {
    if (!c || typeof c !== 'object') return;
    c.card = `card-${i}`;
    if (Array.isArray(c.apps)) apps[c.card] = c.apps.map(String).sort();
  });
  return {record, apps};
}

// What the answer key calls a right review, as cards.json: the dry run's stand-in for a model.
export function rightCards(truth) {
  const candidates = [];
  for (const [name, k] of Object.entries(truth.answer_key.planted)) {
    if (!k.card) continue;
    const p = truth.planted[name];
    candidates.push({id: name, area: p.areas[0], pattern: name, evidence: p.sessions.slice(0, 3), decision: 'kept', reason: 'The answer key keeps it.',
      ...(k.line ? {line: k.line} : {}), apps: k.apps || ['Claude Code', 'Codex']});
  }
  for (const [name, sessions] of Object.entries(truth.traps)) {
    candidates.push({id: `trap-${name}`, area: 'corrections', pattern: name, evidence: sessions.slice(0, 2), decision: 'dropped', reason: 'The answer key drops it.'});
  }
  return {candidates};
}
