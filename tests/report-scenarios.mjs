// Local-only QA previews. Keep the generated HTML outside the site and skill so
// the live sample, installed skill, and release zip never include these fixtures.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {runInNewContext} from 'node:vm';

const source = fs.readFileSync(
  new URL('../plugins/second-look/skills/second-look/report-template.html', import.meta.url),
  'utf8',
);

function replace(html, target, value) {
  assert.ok(typeof target === 'string' ? html.includes(target) : target.test(html),
    `Report template target missing: ${target}`);
  return html.replace(target, () => value);
}

function readSlot(target) {
  const match = source.match(target);
  assert.ok(match, `Report template slot missing: ${target}`);
  return match[1];
}

const scopeSlot = /const SCOPE = (\{[\s\S]*?\});/;
const sampleScope = JSON.parse(readSlot(scopeSlot));
const cubeSlot = 'const CUBE = sampleCube();';

function withoutRecommendations(html, state) {
  html = replace(html, /const HABIT_NOTES = \{[\s\S]*?\};/, 'const HABIT_NOTES = {};');
  html = replace(html, 'id="part-2" data-findings-state="available"',
    `id="part-2" data-findings-state="${state}"`);
  html = replace(html, /  <article id="p-rules"[\s\S]*?(?=  <div class="briefs-empty">)/, '');
  html = replace(html, /    <p class="headline"><strong>Most of these fix[^\n]*\n/, '');
  html = replace(html, /^<section id="last-cycle"[^>]*>[\s\S]*?<\/section>\n/m, '');
  html = replace(html, 'Six recommendations, led by your rules, how new work starts and final checks, plus three more.',
    state === 'sparse' ? 'See what this review could include.' : 'Nothing to recommend this time.');
  html = replace(html, '<span class="def">Recommendation 3, checking beta work before it ships, works better with it.</span>', '');
  html = replace(html, '    <a href="#part-2">See repeat work you could save as a skill →</a>\n', '');
  html = replace(html, /  <div class="auto-next" id="automate-next">[\s\S]*?(?=  <div class="split">)/, '');
  return replace(html, /const LIMIT_RECS = [^\n]+;/, 'const LIMIT_RECS = {};');
}

function fewSessions() {
  const dates = 'Nov 16–29';
  const rows = [
    ['2026-11-16', '2026-11-16', 'coding'],
    ['2026-11-23', '2026-11-25', 'coding'],
    ['2026-11-23', '2026-11-29', 'research'],
  ].map(([week, date, category]) => {
    const counts = {sessions: 1, briefable: 1, build: 1, logged: 1};
    return {week, source: 'codex', category, project: '', ...counts, days: [{date, ...counts}]};
  });
  const scope = {...sampleScope, sources: sampleScope.sources.map(({id, state}) => ({
    id, state: state === 'export' ? 'missing' : state,
  }))};

  let html = withoutRecommendations(source, 'sparse');
  html = replace(html, 'id="overview" data-history="full"', 'id="overview" data-history="sparse"');
  html = replace(html, /<p class="summary">[^\n]*<\/p>/,
    '<p class="summary">These sessions show how you used Codex for coding and research. It’s too early to describe a recurring habit.</p>');
  html = replace(html, '3 sessions from Codex · Oct 26–Nov 8', `3 sessions from Codex · ${dates}`);
  html = replace(html, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
  html = replace(html, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  html = replace(html, /const MILESTONES = [^\n]+;/, 'const MILESTONES = [];');
  return replace(html, 'const LIMITS = sampleLimits();', 'const LIMITS = null;');
}

function sampleRows() {
  const end = readSlot(/(const END = "[^"]+";)/);
  const sources = readSlot(/(const SOURCES = [^\n]+;)/);
  const categories = readSlot(/(const CATS = [^\n]+;)/);
  const build = readSlot(/(const BUILD = [^\n]+;)/);
  const sampleCube = readSlot(/(function sampleCube\(\) \{[\s\S]*?\n  \})\n\n  \/\/ the template's sample limits/);
  return runInNewContext([end, sources, categories, build, sampleCube, 'sampleCube()'].join('\n'));
}

function claude30Days() {
  // Keep the sample's non-Claude history and prune only the expired Claude weeks.
  const cube = sampleRows();
  // A review on Dec 2 keeps logs from Nov 2 and ends with the complete week of Nov 23.
  const cut = '2026-11-02';
  const scope = {retention_days: 30, sources: sampleScope.sources.map(source =>
    source.id === 'claude_code' ? {...source, cut} : source)};
  const rows = cube.filter(row => row.source !== 'claude_code' || row.week >= cut);
  const html = replace(source, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  return replace(html, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
}

// Saved history that starts partway through a year: every app's first week is Jun 22, as in a first one-year review.
function partialYear() {
  const rows = sampleRows().filter(row => row.week >= '2026-06-22');
  return replace(source, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
}

// The review ran in Antigravity, which has no sessions of its own yet: the report says why it shows none.
function reviewAppEmpty() {
  const scope = {...sampleScope, sources: sampleScope.sources.map(source =>
    source.id === 'antigravity' ? {id: 'antigravity', state: 'logs', review_app: true} : source)};
  const rows = sampleRows().filter(row => row.source !== 'antigravity');
  const html = replace(source, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  return replace(html, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
}

// A first review run in Grok Build: Antigravity's only session falls after the charts end, and Claude Code and Codex,
// the apps that log agent work, start three weeks after the others. Report sources says when Antigravity's session was,
// and the Claude Code-only chart tables date each row by the weeks its value covers.
function lateSources() {
  const scope = {...sampleScope, sources: sampleScope.sources.map(source =>
    source.id === 'antigravity' ? {id: 'antigravity', state: 'logs', latest_session: '2026-12-03'} : source)};
  const rows = sampleRows().filter(row => row.week >= '2026-06-22' && row.source !== 'antigravity'
    && (!['claude_code', 'codex'].includes(row.source) || row.week >= '2026-07-13'));
  const html = replace(source, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  return replace(html, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
}

// A claude.ai review with no export: sessions sampled through chat search, so no cube, no limits and no local apps.
function claudeAiSampled() {
  const scope = {sources: sampleScope.sources.map(({id}) =>
    id === 'claude_ai' ? {id, state: 'sampled', sessions: 24, from: '2026-03-31', to: '2026-12-03'}
      : ['chatgpt', 'gemini_web'].includes(id) ? {id, state: 'missing'} : {id, state: 'not_readable'})};
  let html = replace(source, 'id="overview" data-history="full"', 'id="overview" data-history="sampled"');
  html = replace(html, /<p class="def report-span">[^\n]*<\/p>/,
    '<p class="def report-span">This review reads a sample of your claude.ai sessions from Mar 31 to Dec 3, and skills were checked on Dec 3.</p>');
  html = replace(html, /<p class="summary">[^\n]*<\/p>/,
    '<p class="summary"><strong>New work is where things go wrong.</strong> This is based on a sample of 24 sessions. When you start something new, the AI begins before it has the full picture, and that’s where your restarts cluster.</p>');
  html = replace(html, /  <div class="auto-next" id="automate-next">[\s\S]*?(?=  <div class="split">)/, '');
  html = replace(html, cubeSlot, 'const CUBE = [];');
  html = replace(html, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  html = replace(html, /const MILESTONES = [^\n]+;/, 'const MILESTONES = [];');
  html = replace(html, /const LIMIT_RECS = [^\n]+;/, 'const LIMIT_RECS = {};');
  // claude.ai has no folder, so the notes for the next review show, folded, in Settings
  html = replace(html, 'id="review-log" aria-labelledby="review-log-title" hidden>', 'id="review-log" aria-labelledby="review-log-title">');
  html = replace(html, '<div class="body"><pre></pre></div>', '<div class="body"><pre># Second Look profile\nbuilds: a habit-tracking app, for personal and family use\ncadence: not set\n\n## 2026-12-03 (covers Mar 31 – Dec 3, 2026)\nRun: claude.ai\nSnapshot: not measured. 24 sessions opened of 203 listed; no export</pre></div>');
  return replace(html, 'const LIMITS = sampleLimits();', 'const LIMITS = null;');
}

// The collector couldn't read Claude Code's settings (a command sandbox refused the file) and found no Claude Code
// sessions: the report makes no claim about how long logs are kept and offers no "Keep a year of logs" button.
function retentionUnknown() {
  const scope = {...sampleScope, retention_days: null, retention_read_issue: 'unreadable'};
  const rows = sampleRows().filter(row => row.source !== 'claude_code');
  const html = replace(source, scopeSlot, `const SCOPE = ${JSON.stringify(scope)};`);
  return replace(html, cubeSlot, `const CUBE = ${JSON.stringify(rows)};`);
}

// "The same bug fixed again" from SKILL.md's "What they keep correcting": a bug reported again after each fix,
// 5 corrections across 2 sessions. Those sessions also opened on a short request, which the briefing card would
// cite, so the two are merged: one card holds the root-cause rule and the briefing card is gone.
const ROOT_CAUSE_RULE = 'When fixing a bug, first state the root cause and check every place that calls the broken code. ' +
  'Then write a failing test that reproduces it; the fix is done only when that test passes. ' +
  'If the test can’t pass without changing what it checks, stop and tell me why.';

function repeatedBug() {
  const card = `  <article id="p-bug" class="icard">
    <div class="ic-head"><span class="rank">2</span><h3>The same Atlas bug comes back after each fix</h3>
      <p class="ic-tags"><span class="conf sugg">Likely</span> Claude Code</p></div>
    <p class="ic-summary">You report a bug, the AI fixes what you saw, and the same problem shows up again in another form. The reminders list stayed empty through several fixes across two sessions. Both sessions also opened on a short request, so this card covers that too.</p>
    <details class="nested ic-evidence"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 3l5 5-5 5"/></svg><span>Evidence</span></summary>
      <div class="body"><div class="ic-ev">5 corrections across 2 sessions on Nov 18–19, all about the same reminders bug.
    <blockquote>“still not working, the reminders list is empty again”</blockquote>
    <blockquote>“还是不行，提醒还是没有显示”</blockquote></div></div>
    </details>
    <section class="try" id="try-bug" aria-labelledby="try-bug-h" data-app="claude-desktop" data-app-name="Claude Code">
      <div class="try-head"><div class="try-text">
        <h4 id="try-bug-h">Ask Claude Code to add a rule that finds the cause and proves a fix before calling it done.</h4>
        <p class="try-saves"><span class="term" tabindex="0" aria-describedby="saves-bug">Fewer rounds of “still not working” on bug fixes<span class="term-card" role="tooltip" id="saves-bug"><span class="card-h">How this is estimated</span><span class="saves-how">These bugs took 5 follow-up messages to report again. Time saved isn’t measured.</span></span></span></p>
        <p class="fix-status" role="status" aria-live="polite"></p>
      </div><div class="fix-actions" hidden><button type="button" class="fix-approve">Open in Claude Code</button></div></div>
      <details class="nested try-prompt"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 3l5 5-5 5"/></svg><span>View prompt</span></summary>
        <div class="body"><div class="field"><button type="button" class="copy" hidden>Copy</button>
<pre>Add this rule to CLAUDE.md in my atlas project:

${ROOT_CAUSE_RULE}

Check for an equivalent rule first and keep my other instructions. Show me the edit and wait for my yes. Then read back the saved rule.</pre></div></div></details>
    </section>
  </article>

`;
  let html = replace(source, /  <article id="p-brief"[\s\S]*?(?=  <article id="p-trust")/, card);
  html = replace(html, 'led by your rules, how new work starts and final checks',
    'led by your rules, a bug that keeps coming back and final checks');
  assert.equal(html.split(ROOT_CAUSE_RULE).length - 1, 1, 'the root-cause rule appears once');
  assert.equal((html.match(/<article id="p-bug"/g) || []).length, 1, 'one repeated-bug card');
  assert.ok(!html.includes('id="p-brief"'), 'the briefing card is merged into the repeated-bug card');
  assert.match(html, /<section class="try" id="try-bug"[^>]*data-app="claude-desktop"/, 'the card opens in Claude Code');
  assert.equal((html.match(/<article id="p-/g) || []).length, (source.match(/<article id="p-/g) || []).length,
    'merging keeps the card count');
  return html;
}

// The user's AGENTS.md already asks for a new session when one grows long, and long sessions still take most of
// their usage. The card says so and sharpens that line; it never asks to add the rule again (MEL-156).
function existingRule() {
  let html = replace(source, 'an Atlas sync bug and a pricing page.</div>',
    'an Atlas sync bug and a pricing page. Your AGENTS.md already asks for a new session when one grows long ' +
    '(“Propose a new session when the session has grown long”), and these sessions ran on past it, so the line ' +
    'alone hasn’t changed this.</div>');
  html = replace(html, 'Ask Codex to set up a rule that offers a handoff and a fresh session when you switch projects.',
    'Ask Codex to sharpen the new-session line in your AGENTS.md so it names the moment: a switch to another project.');
  html = replace(html, /<pre>Add this rule to my saved rules in Codex and Claude Code:[\s\S]*?<\/pre>/,
    `<pre>In ~/.codex/AGENTS.md, and ~/.claude/CLAUDE.md if it has the same line, find the line that asks you to propose a new session when one grows long. Replace it with:

When I finish a piece of work or move to a different project in the same session, stop before starting the new work. Write a five-line handoff: goal, current state, relevant files, decisions, next step, including unfinished checks. Then suggest I open a new session and paste it. Continue here only if I say so.

Keep my other instructions. Show me the old and new line in each file and wait for my yes. After saving, read both back.</pre>`);
  const card = html.match(/<article id="p-long"[\s\S]*?<\/article>/)[0];
  assert.ok(card.includes('Your AGENTS.md already asks'), 'the evidence names the file that holds the rule');
  assert.ok(!/\b(add|set up|save)\b[^.]*\brules?\b/i.test(card.match(/<h4[^>]*>([\s\S]*?)<\/h4>/)[1]),
    'the headline asks for no new rule');
  return html;
}

const scenarios = {
  full: source,
  'few-sessions': fewSessions(),
  'claude-30-days': claude30Days(),
  'partial-year': partialYear(),
  'review-app-empty': reviewAppEmpty(),
  'late-sources': lateSources(),
  'retention-unknown': retentionUnknown(),
  'claude-ai-sampled': claudeAiSampled(),
  'repeated-bug': repeatedBug(),
  'existing-rule': existingRule(),
  'no-findings': replace(withoutRecommendations(source, 'none'), /<p class="summary">[^\n]*<\/p>/,
    '<p class="summary">You gave the AI more to go on up front over the past year and needed fewer corrections. This review found no clear next step to recommend.</p>'),
};
const output = process.env.SECOND_LOOK_QA_DIR ||
  fs.mkdtempSync(path.join(os.tmpdir(), 'second-look-scenarios-'));
fs.mkdirSync(output, {recursive: true});
for (const [name, html] of Object.entries(scenarios)) {
  const file = path.join(output, name + '.html');
  fs.writeFileSync(file, html);
  console.log(pathToFileURL(file).href);
}
