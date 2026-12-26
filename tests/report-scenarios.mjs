// Local-only QA previews. Keep the generated HTML outside the site and skill so
// the live sample, installed skill, and release zip never include these fixtures.
// Every scenario is built the way a review builds a report: a content file, the candidate record,
// the collector's runs and the schedule, filled into the template by fill_report.py.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {sampleHistory, sinceLastReport} from './sample-history.mjs';

const fixtures = new URL('./fixtures/', import.meta.url);
const read = name => JSON.parse(fs.readFileSync(new URL(name, fixtures), 'utf8'));
const SAMPLE = read('sample-report.content.json');
const CANDIDATES = read('sample-candidates.json');
const WINDOW_RUN = new URL('sample-collector.json', fixtures).pathname;
const FILL = new URL('../plugins/second-look/skills/second-look/scripts/fill_report.py', import.meta.url).pathname;
const HISTORY = sampleHistory();
const SCHEDULE = {enabled: true, every_days: 14, method: 'app', app: 'Codex', agent: null,
  last_review: '2026-11-29', next_due: '2026-12-13', unopened_report: null};
const clone = value => structuredClone(value);

const output = process.env.SECOND_LOOK_QA_DIR ||
  fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-scenarios-'));
fs.mkdirSync(output, {recursive: true});
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-scenario-inputs-'));

// Fill one scenario. claude.ai has no collector run and no schedule file, so those inputs stay out.
// "Since your last report" starts on the review window's first day, Nov 16, as the collector's --review-from does.
const REVIEW_FROM = '2026-11-16', REVIEW_DAY = '2026-11-29';

function fill(name, {content = clone(SAMPLE), candidates = clone(CANDIDATES), history = clone(HISTORY), schedule = SCHEDULE, reviewFrom = REVIEW_FROM, windowRun = null} = {}) {
  // the collector works out "since your last report" from the scenario's own chart data, as the all-history run does
  history.since_last_report = sinceLastReport(history.cube, content.review.first_review ? null : reviewFrom, REVIEW_DAY);
  // a card compares since the last report only when the collector did (SKILL.md, "One comparison: since the last report")
  if (history.since_last_report.status !== 'ok' || content.review.platform !== 'local') {
    for (const card of content.recommendations.cards) {
      if (card.evidence?.text) card.evidence.text = card.evidence.text.replace(/ Since your last report on [^.]*\./, '');
    }
  }
  const file = (suffix, value) => {
    const p = path.join(work, `${name}.${suffix}.json`);
    fs.writeFileSync(p, JSON.stringify(value));
    return p;
  };
  const out = path.join(output, name + '.html');
  const args = [FILL, file('content', content), '--candidates', file('candidates', candidates), '--out', out, '--no-finish'];
  if (content.review.platform === 'local') {
    args.push('--evidence', windowRun ? file('window', windowRun) : WINDOW_RUN, '--evidence', file('history', history), '--schedule', file('schedule', schedule));
  }
  try {
    execFileSync('python3', args, {encoding: 'utf8'});
  } catch (e) {
    throw new Error(`${name}: fill_report.py failed\n${e.stdout}${e.stderr}`);
  }
  // scenarios skip the design check, so run the part that holds every card to the page's comparison
  const claims = execFileSync('python3', ['-c', 'import json, sys; sys.path.insert(0, sys.argv[1]); import check_report as c; ' +
    'print(json.dumps(c.since_problems(open(sys.argv[2], encoding="utf-8").read())))', path.dirname(FILL), out], {encoding: 'utf8'});
  assert.deepEqual(JSON.parse(claims), [], `${name}: a card compares since the last report where the page doesn't`);
  return out;
}

// A first review has no last review to follow up on, so no card comes back from one.
function asFirstReview(content) {
  content.review.first_review = true;
  content.overview.follow_up = null;
  for (const card of content.recommendations.cards) delete card.from_last_review;
}

// A review with nothing kept: no cards, no card links from Skills or the limits, no follow-up to give.
function withoutRecommendations(state) {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  asFirstReview(content);
  Object.assign(content.recommendations, {state, headline: null, cards: [], more_to_act_on: []});
  content.skills.fix.find(row => row.name === 'pr-review').why = null;
  Object.assign(content.habits, {notes: {}, automate: [], limit_recs: {}});
  for (const c of candidates.candidates) {
    c.decision = 'dropped';
    if (c.line && state === 'sparse') c.dropped_because = 'too_few_sessions';
    else if (c.line) Object.assign(c, {dropped_because: 'rule_already_saved',
      existing_rule: {file: 'AGENTS.md', rule: 'Start a new session when the project changes.'}});
    delete c.card;
  }
  return {content, candidates};
}

function fewSessions() {
  const {content, candidates} = withoutRecommendations('sparse');
  Object.assign(content.overview, {
    state: 'sparse',
    summary: {lead: 'These sessions show how you used Codex for coding and research.', body: 'It’s too early to describe a recurring habit.'},
    includes: {line: '3 sessions from Codex · Nov 16–29', rows: [{kind: 'Coding', sessions: 2}, {kind: 'Research', sessions: 1}],
      note: 'Briefed starts needs at least 5 qualifying sessions, and this review has 3. Other measures use their own rules.'},
  });
  delete content.overview.explore;
  content.habits.milestones = [];
  const cube = [
    ['2026-11-16', '2026-11-16', 'coding'],
    ['2026-11-23', '2026-11-25', 'coding'],
    ['2026-11-23', '2026-11-29', 'research'],
  ].map(([week, date, category]) => {
    const counts = {sessions: 1, briefable: 1, build: 1, logged: 1};
    return {week, source: 'codex', category, project: '', ...counts, days: [{date, ...counts}]};
  });
  const scope = {...HISTORY.scope, sources: HISTORY.scope.sources.map(({id, state}) => ({
    id, state: state === 'export' ? 'missing' : state,
  }))};
  return fill('few-sessions', {content, candidates, history: {...clone(HISTORY), cube, scope, limits: null}});
}

// The history keeps everything but what the scenario changes: chart data and sources only.
function withHistory(name, change) {
  const history = clone(HISTORY);
  change(history);
  return fill(name, {history});
}

const setSource = (history, id, value) => {
  history.scope.sources = history.scope.sources.map(source => source.id === id ? value(source) : source);
};

// Keep the sample's non-Claude history and prune only the expired Claude weeks.
// A review on Dec 2 keeps logs from Nov 2 and ends with the complete week of Nov 23.
const claude30Days = () => withHistory('claude-30-days', history => {
  const cut = '2026-11-02';
  setSource(history, 'claude_code', source => ({...source, cut}));
  history.cube = history.cube.filter(row => row.source !== 'claude_code' || row.week >= cut);
});

// Saved history that starts partway through a year: every app's first week is Jun 22, as in a first one-year review.
const partialYear = () => withHistory('partial-year', history => {
  history.cube = history.cube.filter(row => row.week >= '2026-06-22');
});

// A first review of someone with more than 1,000 sessions in the past year (MEL-186): it read the most recent ones,
// from Monday Oct 5, and left the older ones to be asked for. The coverage line, Report sources and the charts'
// earlier weeks all say so, and offer no "Keep a year of logs" button for weeks that are still on the computer.
function firstReviewRecent() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES), history = clone(HISTORY);
  const cut = '2026-10-05', local = ['claude_code', 'codex', 'cursor', 'antigravity'];
  const older = {sessions: 3912, first: '2025-11-30', last: '2026-10-04', by_app: {claude_code: 2930, codex: 870, cursor: 112}};
  asFirstReview(content);
  candidates.review.window = [cut, candidates.review.window[1]];
  history.cube = history.cube.filter(row => local.includes(row.source) && row.week >= cut);
  history.first_review = {staged: true, from: cut, sessions_read: 1240, sessions_found: 1251, older};
  history.scope.first_review = {from: cut, sessions_read: 1240, older};
  history.scope.sources = history.scope.sources.map(source =>
    !local.includes(source.id) ? {id: source.id, state: 'missing'}
      : older.by_app[source.id] ? {id: source.id, state: 'logs', cut, cut_reason: 'not_read'} : {id: source.id, state: source.state});
  // the review ran in Codex, so the section at the end of each page opens Codex
  history.scope.sources.find(source => source.id === 'codex').review_app = true;
  const out = fill('first-review-recent', {content, candidates, history});
  const html = fs.readFileSync(out, 'utf8');
  assert.match(html, /<p class="def report-span">This review reads your most recent 1,240 sessions, from Oct 5 to Nov 29\. About 3,912 older sessions from the past year weren’t read\. To add them, ask Second Look to “read my older sessions”\. Charts and 4-week numbers run through/,
    'the coverage line gives the count read, the first day and the older sessions left');
  assert.match(html, /"first_review": \{"from": "2026-10-05", "sessions_read": 1240/, 'SCOPE carries what the first review read');
  assert.ok(!/data-label="Keep a year of logs"[^>]*>\s*<div><h3 id="work-mix-gap-h">Sessions before/.test(html), 'unread weeks offer no retention fix');
  return out;
}

// A first review over a year when the apps kept only six months (MEL-200): the coverage line starts on the first saved
// session, as the Habits page does, and Codex, which began in the last 4 weeks, is counted and named.
function firstReviewYear() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES), history = clone(HISTORY);
  asFirstReview(content);
  content.habits.notes = {};
  candidates.review.window = ['2025-11-30', candidates.review.window[1]];
  history.cube = history.cube.filter(row => row.week >= '2026-06-22' && (row.source !== 'codex' || row.week >= '2026-11-09'));
  const out = fill('first-review-year', {content, candidates, history});
  const html = fs.readFileSync(out, 'utf8');
  assert.match(html, /<p class="def report-span">This review reads your sessions from Jun 22 to Nov 29\. Your apps kept nothing older\. Charts and 4-week numbers run through Nov 29,/,
    'the coverage line starts on the first saved session');
  assert.match(html, /const SCOPE = \{[^\n]*"first_day": "2026-06-22"/, 'SCOPE carries the first saved day for the Habits page');
  return out;
}

// A later review where Grok Build has no sessions since the last report: the comparison still counts it, and the Habits page says so.
const appGone = () => {
  const content = clone(SAMPLE), history = clone(HISTORY);
  content.habits.notes = {};
  history.cube = history.cube.filter(row => row.source !== 'cursor' || row.week < '2026-11-02');
  return fill('app-gone', {content, history});
};

// One main app before and since the last report, plus whatever the scenario adds, with a written summary for all five questions (MEL-212).
const FIVE_NOTES = Object.fromEntries(['clear', 'check', 'delegate', 'automate', 'usage']
  .map(id => [id, {lead: `Written lead for ${id}.`, body: `Written body for ${id}.`}]));
const NOW_WEEKS = ['2026-11-02', '2026-11-09', '2026-11-16', '2026-11-23'];
function mainApp(name, change, notes = FIVE_NOTES) {
  const content = clone(SAMPLE), history = clone(HISTORY);
  content.habits.notes = clone(notes);
  history.cube = history.cube.filter(row => row.source === 'claude_code');
  change(history);
  return fill(name, {content, history});
}
// Codex's one session counts in every chart, so it reaches all five pages
const oneSession = (source, week) => ({week, source, category: 'coding', project: '', sessions: 1, prompts: 4, briefable: 1, build: 1, edited: 1,
  logged: 1, metered: 1, usage: 1000, start_tokens: 20000});
const oneSessionNow = () => mainApp('one-session-now', h => h.cube.push(oneSession('codex', '2026-11-16')));
const oneSessionBefore = () => mainApp('one-session-before', h => h.cube.push(oneSession('codex', '2026-10-19')));
// the main app changed two weeks before the last report: Claude Code stops where Codex begins
const appsSwapped = () => mainApp('apps-swapped', h => {
  h.cube.forEach(row => { if (NOW_WEEKS.includes(row.week)) row.source = 'codex'; });
});
// The last report was two days ago, under the 7 days a comparison needs, so Habits shows the overview alone.
const soonAfterLastReport = () => fill('soon-after-last-report', {reviewFrom: '2026-11-27'});

// The review ran in Antigravity, which has no sessions of its own yet: the report says why it shows none.
const reviewAppEmpty = () => withHistory('review-app-empty', history => {
  setSource(history, 'antigravity', () => ({id: 'antigravity', state: 'logs', review_app: true}));
  history.cube = history.cube.filter(row => row.source !== 'antigravity');
});

// A first review run in Grok Build: Antigravity's only session falls after the charts end, and Claude Code and Codex,
// the apps that log agent work, start three weeks after the others. Report sources says when Antigravity's session was,
// and the Claude Code-only chart tables date each row by the weeks its value covers.
const lateSources = () => withHistory('late-sources', history => {
  setSource(history, 'antigravity', () => ({id: 'antigravity', state: 'logs', latest_session: '2026-12-03'}));
  history.cube = history.cube.filter(row => row.week >= '2026-06-22' && row.source !== 'antigravity'
    && (!['claude_code', 'codex'].includes(row.source) || row.week >= '2026-07-13'));
});

// The collector couldn't read Claude Code's settings (a command sandbox refused the file) and found no Claude Code
// sessions: the report makes no claim about how long logs are kept and offers no "Keep a year of logs" button.
const retentionUnknown = () => withHistory('retention-unknown', history => {
  Object.assign(history.scope, {retention_days: null, retention_read_issue: 'unreadable'});
  history.cube = history.cube.filter(row => row.source !== 'claude_code');
});

// A claude.ai review with no export: sessions sampled through chat search, so no cube, no limits and no local apps.
function claudeAiSampled() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  asFirstReview(content);
  Object.assign(content.review, {date: '2026-12-03', platform: 'claude_ai'});
  Object.assign(candidates.review, {date: '2026-12-03', window: ['2026-03-31', '2026-12-03'], app: 'claude.ai'});
  Object.assign(content.overview, {
    state: 'sampled',
    follow_up: null,
    summary: {lead: 'New work is where things go wrong.',
      body: 'This is based on a sample of 24 sessions. When you start something new, the AI begins before it has the full picture, and that’s where your restarts cluster.'},
    includes: {line: '24 sessions sampled from claude.ai · Mar 31–Dec 3', note: null, rows: [
      {kind: 'Writing', sessions: 9}, {kind: 'Research', sessions: 7}, {kind: 'Planning & ideas', sessions: 5}, {kind: 'Questions & advice', sessions: 3}]},
  });
  delete content.overview.explore.habits;
  const scope = HISTORY.scope.sources.map(({id}) =>
    id === 'claude_ai' ? {id, state: 'sampled', sessions: 24, from: '2026-03-31', to: '2026-12-03'}
      : ['chatgpt', 'gemini_web'].includes(id) ? {id, state: 'missing'} : {id, state: 'not_readable'});
  Object.assign(content.habits, {milestones: [], automate: [], limit_recs: {}, scope});
  content.settings = {schedule: null};
  // claude.ai has no folder, so the notes for the next review show, folded, in Settings
  content.notes_for_next_review = '# Second Look profile\nbuilds: a habit-tracking app, for personal and family use\ncadence: not set\n\n' +
    '## 2026-12-03 (covers Mar 31 – Dec 3, 2026)\nRun: claude.ai\nSnapshot: not measured. 24 sessions opened of 203 listed; no export';
  const out = fill('claude-ai-sampled', {content, candidates});
  const html = fs.readFileSync(out, 'utf8');
  assert.match(html, /const CUBE = \[\];/, 'a sample has no weekly history');
  assert.match(html, /const LIMITS = null;/, 'claude.ai has no limits section');
  assert.ok(html.includes('<pre># Second Look profile'), 'the notes for the next review are in Settings');
  return out;
}

// "The same bug fixed again" from SKILL.md's "What they keep correcting": a bug reported again after each fix,
// 5 corrections across 2 sessions. Those sessions also opened on a short request, which the briefing card would
// cite, so the two are merged: one card holds the root-cause rule and the briefing card is gone.
const ROOT_CAUSE_RULE = 'When fixing a bug, first state the root cause and check every place that calls the broken code. ' +
  'Then write a failing test that reproduces it; the fix is done only when that test passes. ' +
  'If the test can’t pass without changing what it checks, stop and tell me why.';

function repeatedBug() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  const cards = content.recommendations.cards;
  cards[cards.findIndex(card => card.id === 'p-brief')] = {
    id: 'p-bug',
    title: 'The same Atlas bug comes back after each fix',
    sure: 'Likely',
    apps: ['Claude Code'],
    summary: 'You report a bug, the AI fixes what you saw, and the same problem shows up again in another form. The reminders list ' +
      'stayed empty through several fixes across two sessions. Both sessions also opened on a short request, so this card covers that too.',
    evidence: {text: '5 corrections across 2 sessions on Nov 18–19, all about the same reminders bug.',
      quote: ['still not working, the reminders list is empty again', '还是不行，提醒还是没有显示']},
    rule_comparison: null,
    recommendation: {
      app: 'claude-desktop',
      action: 'Ask Claude Code to add a rule that finds the cause and proves a fix before calling it done.',
      saves: {text: 'Fewer rounds of “still not working” on bug fixes',
        how: 'These bugs took 5 follow-up messages to report again. Time saved isn’t measured.'},
      prompt: `Add this rule to CLAUDE.md in my atlas project:\n\n${ROOT_CAUSE_RULE}\n\nCheck for an equivalent rule first and keep my other instructions. ` +
        'Show me the edit and wait for my yes. Then read back the saved rule.',
    },
  };
  // the bug card is new to this review, and it holds the brief recommendation the last review asked to try more
  content.overview.follow_up.revise = [];
  candidates.candidates.find(c => c.card === 'p-brief').card = 'p-bug';
  const out = fill('repeated-bug', {content, candidates});
  const html = fs.readFileSync(out, 'utf8');
  assert.equal(html.split(ROOT_CAUSE_RULE).length - 1, 1, 'the root-cause rule appears once');
  assert.equal((html.match(/<article id="p-bug"/g) || []).length, 1, 'one repeated-bug card');
  assert.ok(!html.includes('id="p-brief"'), 'the briefing card is merged into the repeated-bug card');
  assert.match(html, /<section class="try" id="try-bug"[^>]*data-app="claude-desktop"/, 'the card opens in Claude Code');
  const bug = html.match(/<article id="p-bug"[\s\S]*?<\/article>/)[0];
  assert.equal((bug.match(/<blockquote>/g) || []).length, 2, 'both corrections are quoted');
  assert.equal((html.match(/<article id="p-/g) || []).length, SAMPLE.recommendations.cards.length, 'merging keeps the card count');
  return out;
}

// The user's AGENTS.md already asks for a new session when one grows long, and long sessions still take most of
// their usage. The card says so and sharpens that line; it never asks to add the rule again (MEL-156).
function existingRule() {
  const content = clone(SAMPLE);
  const card = content.recommendations.cards.find(c => c.id === 'p-long');
  card.evidence.text += ' Your AGENTS.md already asks for a new session when one grows long ' +
    '(“Propose a new session when the session has grown long”), and these sessions ran on past it, so the line alone hasn’t changed this.';
  card.recommendation.action = 'Ask Codex to sharpen the new-session line in your AGENTS.md so it names the moment: a switch to another project.';
  card.recommendation.prompt = `In ~/.codex/AGENTS.md, and ~/.claude/CLAUDE.md if it has the same line, find the line that asks you to propose a new session when one grows long. Replace it with:

When I finish a piece of work or move to a different project in the same session, stop before starting the new work. Write a five-line handoff: goal, current state, relevant files, decisions, next step, including unfinished checks. Then suggest I open a new session and paste it. Continue here only if I say so.

Keep my other instructions. Show me the old and new line in each file and wait for my yes. After saving, read both back.`;
  const out = fill('existing-rule', {content});
  const article = fs.readFileSync(out, 'utf8').match(/<article id="p-long"[\s\S]*?<\/article>/)[0];
  assert.ok(article.includes('Your AGENTS.md already asks'), 'the evidence names the file that holds the rule');
  assert.ok(!/\b(add|set up|save)\b[^.]*\brules?\b/i.test(article.match(/<h4[^>]*>([\s\S]*?)<\/h4>/)[1]),
    'the headline asks for no new rule');
  return out;
}

// Three different design corrections in one project share one idea, so one card asks for one principles file, drafted
// from the user's own words (SKILL.md, "One principles file"). A rule for each would never cover the next choice (MEL-257).
function principlesFile() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  const corrections = [
    {what: 'fewer colors', quote: 'too many colors on this page, one is enough', evidence: ['claude_code:00000100'], on: 'Nov 18'},
    {what: 'no table borders', quote: 'drop the borders, the spacing already separates the rows', evidence: ['claude_code:00000101'], on: 'Nov 21'},
    {what: 'one button per form', quote: 'four buttons is too many, leave the one people need', evidence: ['claude_code:00000101'], on: 'Nov 21'},
  ];
  const cards = content.recommendations.cards;
  cards.splice(cards.findIndex(card => card.id === 'p-routines'), 0, {
    id: 'p-design',
    title: 'Your design corrections in Atlas share one idea',
    sure: 'Likely',
    apps: ['Claude Code'],
    summary: 'You corrected three different design choices in Atlas, and each time you asked for a calmer screen. ' +
      'A rule for each one wouldn’t tell the AI what to do with the next choice.',
    evidence: {text: '3 different corrections across 2 sessions on Nov 18 and Nov 21.', quote: corrections.slice(0, 2).map(c => c.quote)},
    rule_comparison: null,
    recommendation: {
      app: 'claude-desktop',
      action: 'Ask Claude Code to draft a short design principles file from your own words.',
      saves: {text: 'Fewer rounds of design fixes in Atlas', how: null},
      prompt: `Draft a short design principles file for my Atlas project. Second Look found 3 different corrections of mine that seem to share one idea: keep each screen calm.

My corrections, in my words:
${corrections.map(c => `- "${c.quote}" (${c.on})`).join('\n')}

1. Look for a file in the project that already holds design principles, whatever its name. If there is one, add to it and don't start a second one. Otherwise draft docs/DESIGN.md.
2. Write the principles from these corrections only. Use my words, put each correction under the principle it supports, and add nothing I didn't say. If two of them disagree, ask me which one holds.
3. Draft one line for the project's instruction file (CLAUDE.md) that says to read that file before design work. Don't copy or import the principles there, so it doesn't load in every session. If a line already points to the file, keep it.
4. Show me both edits in full and wait for my yes before you save either. Then read both back.`,
    },
  });
  candidates.candidates.push({id: 'c-design', area: 'corrections', pattern: 'Three design corrections in Atlas ask for a calmer screen.',
    evidence: ['claude_code:00000100', 'claude_code:00000101'], decision: 'kept', reason: '3 different corrections across 2 sessions share one idea.',
    card: 'p-design', already_done: null, existing_rule: null,
    principles: {project: 'Atlas', kind: 'design', principle: 'Keep each screen calm', file: 'docs/DESIGN.md',
      corrections: corrections.map(({what, quote, evidence}) => ({what, quote, evidence}))}});
  const out = fill('principles-file', {content, candidates});
  const html = fs.readFileSync(out, 'utf8');
  // scenarios skip the design check, so run the part that judges this card
  const problems = execFileSync('python3', ['-c', 'import json, sys; sys.path.insert(0, sys.argv[1]); import check_report as c; ' +
    'print(json.dumps(c.principles_problems(open(sys.argv[2], encoding="utf-8").read(), json.loads(sys.argv[3]))))',
  path.dirname(FILL), out, JSON.stringify(candidates)], {encoding: 'utf8'});
  assert.deepEqual(JSON.parse(problems), []);
  assert.equal((html.match(/<article id="p-design"/g) || []).length, 1, 'one card holds the three corrections');
  assert.equal((html.match(/<article id="p-/g) || []).length, SAMPLE.recommendations.cards.length + 1, 'no rule card for each correction');
  return out;
}

// Few sessions asked for sources, what could break or a critique, while the AI did test its own changes, so the card
// recommends the question rule in place of the verify skill (SKILL.md, "The question rule").
function questionRule() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES), history = clone(HISTORY);
  const windowRun = JSON.parse(fs.readFileSync(WINDOW_RUN, 'utf8'));
  // the numbers behind the card: 5 of the window's 35 build sessions asked, and the AI checked most of what it shipped
  Object.assign(windowRun.agent_checks, {agent_checked: 78, unchecked_ships: 2, shipped_checked: 14});
  let left = 5;
  for (const week of history.cube.filter(r => r.week >= '2026-11-16')) {
    const local = ['claude_code', 'codex'].includes(week.source);
    for (const day of week.days) {
      if (!local) day.build = 0;
      day.checked = local ? Math.min(left, day.checked) : 0;
      left -= day.checked;
      Object.assign(day, {agent_checked: day.edited, unchecked_ships: 0});
    }
    for (const key of ['build', 'checked', 'agent_checked', 'unchecked_ships']) week[key] = week.days.reduce((sum, day) => sum + day[key], 0);
  }
  const row = line => candidates.candidates.find(c => c.line === line);
  Object.assign(row('output_checks'), {pattern: 'Finished work rarely gets a hard question.', decision: 'kept', card: 'p-trust', already_done: [5, 35],
    reason: '5 of 35 build sessions asked for a check (14.3%): the line is under a quarter'});
  Object.assign(row('unchecked_ships'), {pattern: 'Considered, no card.', decision: 'dropped', already_done: [14, 16],
    reason: '14 of 16 sessions that shipped code checked it first: the line is half or fewer'});
  delete row('unchecked_ships').card;
  const card = content.recommendations.cards.find(c => c.id === 'p-trust');
  Object.assign(card, {
    title: 'Finished work rarely gets a hard question',
    apps: ['Claude Code', 'Codex'],
    summary: 'You ask for the next change more often than you ask what could be wrong with the last one. ' +
      'Tests show that a change runs. They don’t question the plan or the choices the AI made for you.',
    evidence: {text: '5 of 35 build and research sessions asked for sources, what could break or a critique, Nov 16–29. ' +
      'The logs can’t see checks you did yourself in a browser.'},
    recommendation: {
      app: 'codex',
      action: 'Ask Codex to set up a rule that has a fresh AI try to prove Atlas beta changes wrong before you share them.',
      saves: {text: 'Means fewer surprises after you share. The extra check uses more of your usage, so it runs only on Atlas beta changes.', how: null},
      prompt: `Save a rule for me in Codex and Claude Code. Second Look found that 5 of my 35 build and research sessions asked for sources, what could break or a critique, Nov 16–29.

"Before you tell me a change to the Atlas beta is ready, start a fresh helper agent. Give it the result and where to check it, never your reasoning, and ask it to prove the result wrong. Then tell me what it found, which part is hardest to undo, what wasn't checked and which decisions you made for me. Skip this for small changes and quick questions."

First look for a rule or skill I already have that does part of this. Improve that one and don't add a second. If an app can't start a helper agent, write its rule to give me a prompt I can paste into a new session instead, with the result and where to check it but not your reasoning.

Keep my other instructions and point out any that conflict. Show me the exact text and the file it goes in for each app, and wait for my yes before you save. Then read back what changed and tell me which apps to test in a fresh session. If you can't update an app, give me the text to paste and where it goes.`,
    },
  });
  const out = fill('question-rule', {content, candidates, history, windowRun});
  const html = fs.readFileSync(out, 'utf8');
  // the script that decides these cards agrees with the record above
  const input = (name, value) => { const p = path.join(work, `question-rule.${name}.json`); fs.writeFileSync(p, JSON.stringify(value)); return p; };
  const rows = JSON.parse(execFileSync('python3', [path.join(path.dirname(FILL), 'select_cards.py'), '--evidence', input('window', windowRun), '--evidence', input('all', history)], {encoding: 'utf8'})).cards;
  for (const line of ['output_checks', 'unchecked_ships']) {
    const {decision, already_done} = rows.find(r => r.line === line);
    assert.deepEqual({decision, already_done}, {decision: row(line).decision, already_done: row(line).already_done}, line);
  }
  assert.deepEqual(rows.find(r => r.line === 'output_checks').apps, ['claude_code', 'codex'], 'the card names the apps the row does');
  assert.match(html, /prove Atlas beta changes wrong/);
  assert.doesNotMatch(html.match(/<article id="p-trust"[\s\S]*?<\/article>/)[0], /VERIFY\.md/, 'one card, one fix');
  return out;
}

function noFindings() {
  const {content, candidates} = withoutRecommendations('none');
  content.overview.summary = {lead: 'You gave the AI more to go on up front over the past year and needed fewer corrections.',
    body: 'This review found no clear next step to recommend.'};
  content.overview.explore.recommendations = 'Nothing to recommend this time.';
  return fill('no-findings', {content, candidates});
}

// Skills are installed and every check ran, but nothing needs a fix or a look. The Skills page stays: it gives the count,
// says what was checked, and links one card to the sample report's Skills page instead of showing empty tables.
function skillsAllCurrent() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  Object.assign(content.skills, {
    headline: {lead: 'All 24 skills you use are up to date.', body: 'Nothing needs a fix this time.'},
    scan_line: 'Checked Nov 29: the 9 skills you wrote and the 15 you installed, across Claude Code, Codex and Cursor.',
    fix: [], look: [],
  });
  content.overview.explore.skills = 'All 24 skills you use are up to date.';
  content.recommendations.more_to_act_on = (content.recommendations.more_to_act_on || []).filter(row => row !== 'skills');
  Object.assign(candidates.skills, {fix: [], look: [], unverified: []});
  delete candidates.skills.fixed_by_card;
  const out = fill('skills-all-current', {content, candidates});
  const part = fs.readFileSync(out, 'utf8').match(/<div class="part page" id="part-3"[\s\S]*?(?=<div class="part page")/)[0];
  assert.match(part, /<div class="dests skills-clear">/, 'the sample card shows');
  assert.match(part, /href="https:\/\/txz8096\.github\.io\/second-look\/sample-report\.html#part-3"/, 'the card opens the sample Skills page');
  assert.ok(!part.includes('id="fix-first"') && !part.includes('>Worth a look</h3>'), 'no empty tables');
  return out;
}

// "Skills to fix" where installed skills are only behind their source (MEL-195). With two cards the page shows
// "More to act on", and its Skills line, the note under the heading and the Overview say what the rows are:
// updates are never called wrong or broken. `withWrong` keeps the sample's five confirmed-wrong skills beside them.
function skillsUpdates(name, withWrong) {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  const updates = Array.from({length: 26}, (_, i) => `installed-skill-${i + 1}`);
  const wrong = withWrong ? content.skills.fix : [];
  // the first new card and the one the last review asked to try more, which "Try more" links to
  const kept = content.recommendations.cards.filter((card, i) => i === 0 || card.from_last_review).map(card => card.id);
  content.recommendations.cards = content.recommendations.cards.filter(card => kept.includes(card.id));
  content.recommendations.more_to_act_on = ['fix_first'];
  for (const [app, recs] of Object.entries(content.habits.limit_recs)) {
    content.habits.limit_recs[app] = recs.filter(([card]) => kept.includes(card));
  }
  for (const c of candidates.candidates) {
    if (c.card && !kept.includes(c.card)) {
      c.decision = 'dropped';
      delete c.card;
    }
  }
  content.skills.fix = [...wrong.filter(row => !row.fix.card || kept.includes(row.fix.card)), {
    name: '26 installed skills', skills: updates, update: true, issue: 'have updates at their source', why: null,
    fix: {app: 'claude-desktop', minutes: 5, line: 'Ask Claude Code to update them from their source.',
      prompt: `Update these installed skills from their source: ${updates.join(', ')}.\nThen tell me in plain words what changed, and wait for my yes before you save it.`},
  }];
  // the sample's pr-review row points to recommendation 2, which this page doesn't have
  for (const row of content.skills.fix) if (row.name === 'pr-review') row.why = null;
  content.skills.look = [];
  const count = withWrong ? 'Five skills give wrong information today, and 26 installed skills have updates at their source.'
    : '26 of the 50 skills you use have updates at their source.';
  content.skills.headline = {lead: count, body: withWrong ? content.skills.headline.body
    : 'None is confirmed wrong. Updating them keeps your sessions on the current version.'};
  content.overview.explore.skills = count;
  Object.assign(candidates.skills, {checked: 50, fix: content.skills.fix.flatMap(row => row.skills), look: []});
  const out = fill(name, {content, candidates});
  const html = fs.readFileSync(out, 'utf8');
  const more = html.match(/<section class="explore briefs-more"[^>]*>[\s\S]*?<\/section>/)[0];
  const line = more.match(/<span class="dest-t">Skills to fix<\/span><span class="dest-d">([^<]*)/)[1];
  const note = html.match(/<h3>Skills to fix<\/h3><p class="sec-note">([^<]*)/)[1];
  assert.ok(!/ hidden>/.test(more.slice(0, more.indexOf('>') + 1)), 'More to act on shows with two cards');
  if (withWrong) {
    assert.equal(line, 'Five skills give wrong information or don’t work, and 26 installed skills have updates.');
    assert.match(note, /gives wrong information, doesn’t work today or has an update at its source/);
  } else {
    // the check for MEL-195: with only updates in the table, nothing on the way to it says wrong or broken
    assert.equal(line, '26 installed skills have updates at their source.');
    for (const [where, text] of [['More to act on', line], ['the note under Skills to fix', note]]) {
      assert.ok(!/wrong information|work\b|broken/.test(text), `${where} calls skills with updates wrong or broken: "${text}"`);
    }
    assert.match(note, /^These installed skills have a newer version at their source\./);
  }
  // one count of skills in the Overview's Skills row, the Skills summary and More to act on
  const number = text => text.match(/\b26\b/)?.[0];
  assert.deepEqual([content.overview.explore.skills, content.skills.headline.lead, line].map(number), ['26', '26', '26'],
    'the Overview, the Skills summary and More to act on give the same count');
  assert.ok(html.includes(count), 'the Skills summary is in the report');
  return out;
}

// A later review where last review's "Brief before big new tasks" wasn't tried and its pattern didn't come up again
// (MEL-204). The card comes back after the new cards, marked "From your last review", with last review's evidence
// and its dates; its row under "Try more" links to it by number. The candidate keeps the last review's session IDs.
function carriedCard() {
  const content = clone(SAMPLE), candidates = clone(CANDIDATES);
  const card = content.recommendations.cards.find(c => c.id === 'p-brief');
  Object.assign(card, {
    summary: 'Your last review found new work starting on a short request, with who it’s for ' +
      'arriving over the next few messages. You haven’t started new work since, so this is still the step to try when you do.',
    evidence: {text: 'From your last review on Nov 15: 9 of your 14 restarts in the 4 weeks before it were sessions on new work, ' +
      'including 3 Atlas onboarding sessions on Nov 4–5. No session since then started new work.',
      quote: 'build the onboarding flow for atlas, keep it simple',
      quote_note: 'How 2 of the 3 onboarding restarts opened.'},
  });
  const row = content.overview.follow_up.revise[0];
  row.detail = 'You haven’t started new work since your last review, so there was no chance to try it.';
  const cand = candidates.candidates.find(c => c.card === 'p-brief');
  Object.assign(cand, {from_last_review: '2026-11-15', evidence: ['claude_code:0000000a', 'codex:0000000b'],
    reason: 'Not tried yet; no new work in this window, so the card keeps the last review’s evidence'});
  const out = fill('carried-card', {content, candidates});
  const html = fs.readFileSync(out, 'utf8');
  const ids = [...html.matchAll(/<article id="(p-[a-z-]+)" class="icard">/g)].map(m => m[1]);
  assert.deepEqual(ids.slice(-2), ['p-brief', 'p-retro'], 'the card from the last review follows the new cards, before the retro card');
  const article = html.match(/<article id="p-brief"[\s\S]*?<\/article>/)[0];
  assert.match(article, /<span class="rank">7<\/span>/, 'it is card 7');
  assert.equal((html.match(/From your last review<\/span>/g) || []).length, 1, 'only that card has the pill');
  assert.match(article, /<span class="pill ok carried">From your last review<\/span>/, 'it is marked as from the last review');
  assert.ok(article.includes('From your last review on Nov 15') && article.includes('Nov 4–5'), 'it keeps the last review’s evidence and dates');
  assert.match(html, /no chance to try it\. <a href="#p-brief">See card 7<\/a><\/p>/, 'Try more links to the card by number');
  return out;
}

// No schedule yet: Settings, and the end of Recommendations and Skills, each offer to set one up.
function noSchedule() {
  const out = fill('no-schedule', {schedule: {...SCHEDULE, enabled: false, method: null, app: null, next_due: null}});
  const html = fs.readFileSync(out, 'utf8');
  assert.equal((html.match(/<section class="schedule-end" [^>]*>/g) || []).length, 2, 'Recommendations and Skills each end with the suggestion');
  assert.ok(!/<section class="schedule-end" [^>]*hidden>/.test(html), 'the page-end suggestions show');
  assert.equal((html.match(/<section class="try try-schedule"/g) || []).length, 3, 'one suggestion in Settings and one at each page end');
  return out;
}

const scenarios = {
  full: () => fill('full'),
  'few-sessions': fewSessions,
  'claude-30-days': claude30Days,
  'partial-year': partialYear,
  'first-review-recent': firstReviewRecent,
  'first-review-year': firstReviewYear,
  'app-gone': appGone,
  'one-session-now': oneSessionNow,
  'one-session-before': oneSessionBefore,
  'apps-swapped': appsSwapped,
  'soon-after-last-report': soonAfterLastReport,
  'review-app-empty': reviewAppEmpty,
  'late-sources': lateSources,
  'retention-unknown': retentionUnknown,
  'claude-ai-sampled': claudeAiSampled,
  'repeated-bug': repeatedBug,
  'existing-rule': existingRule,
  'principles-file': principlesFile,
  'question-rule': questionRule,
  'no-findings': noFindings,
  'skills-all-current': skillsAllCurrent,
  'skills-updates-only': () => skillsUpdates('skills-updates-only', false),
  'skills-updates-and-wrong': () => skillsUpdates('skills-updates-and-wrong', true),
  'no-schedule': noSchedule,
  'carried-card': carriedCard,
};
try {
  for (const build of Object.values(scenarios)) console.log(pathToFileURL(build()).href);
} finally {
  fs.rmSync(work, {recursive: true, force: true});
}
