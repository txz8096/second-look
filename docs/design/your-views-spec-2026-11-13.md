# Your views: pinned charts and tracked fixes

Status: **Paused for product review by Melissa on 2026-11-14. Do not implement Your views
until she resumes the design discussion.** The original 2026-11-13 decisions and draft are
preserved below; the checkpoint immediately below distinguishes those decisions from later
recommendations that Melissa has not yet accepted. Nothing in this checkpoint authorizes
building saved views or follow-ups. Project filtering and extended history are separate,
already-authorized work; their implementation status belongs in
[the project filter spec](project-filter-spec-2026-11-13.md).

## Resume checkpoint — 2026-11-14

Melissa wants to pause because saving and customizing views involve more product decisions
than initially expected. This document should preserve the discussion so she can return without
reconstructing it. The latest request is to record decisions, not to approve the assistant's
latest recommendations.

### Agreed decisions to carry forward

The original decisions remain recorded in “Decisions (Melissa, 2026-11-13)” below: a dedicated
Your views page, a five-view cap, the user's words on each view, existing charts with saved
filters rather than arbitrary new metrics, fix-linked views, and local-app support in v1.
These are the prior baseline, not proof that the unresolved behavior below is settled.

The subsequent project/time discussion established these requirements for saved views:

- Use **Unknown**, not Uncategorized or No project recorded, when membership is unavailable.
- Follow recorded app projects or usable workspace folders; Git/GitHub is not required.
- Automatically combine matching project names across apps, with remembered user corrections
  for exceptions. Do not require users to merge every matching group manually.
- Keep project identity separate from its display name. Verified renames preserve history and
  saved references; unresolved moves/splits need clarification rather than a silent guess.
- Recover older project metadata from available source logs without fabricating missing data.
  This is backfill; it does not mean extending the chart window by itself.
- Allow All history and custom dates beyond 12 months whenever history exists. Available data
  determines project options. Missing data in a saved view should produce an explanation,
  not break the report or silently remove the view.
- Project/employer names are acceptable in private reports; public samples use fictional names.
- Chart filters do not filter report-wide findings or fixes.

See the project spec for the detailed grouping, identity and history requirements. Its exact
name-normalization algorithm is an implementation proposal, not an additional user decision.

### Two needs discussed, with the distinction still under review

| Need | Example | Purpose |
|---|---|---|
| Save a view | “Show my Codex restarts for Second Look.” | Remember a chart and its filters across reviews. |
| Follow up on a change | “I added a planning step; check in two weeks whether I restart less.” | Revisit whether a change helped, using the available evidence. |

“Pin” means save a view. “Bet” means an expectation that a change will help. `keep_if` is the
condition for keeping that change. These are explanations of draft terminology, not approved UI copy.

The original decision treats both needs as one feature. The assistant later proposed separating
“Saved views” and “Follow-ups” conceptually while sharing chart components. **Melissa has not
chosen between those models or approved those labels.** Preserve this tension rather than
silently replacing the original decision.

### Review questions and recommendations — not yet approved

| Question in plain language | Assistant's recommendation | What remains to decide |
|---|---|---|
| Why save something that filters can recreate? | Saving remembers what matters across reviews, even when filtering takes only two clicks. Keep saved views. | Whether this recurring need justifies the feature now, and whether both creation paths belong in v1. |
| Who decides whether a change helped? | Compute chart values consistently; let the agent explain evidence and the user choose keep, adjust or remove. Numerical success rules need not be mandatory. | Whether `keep_if` stays free text, becomes structured, or supports both; what the checker validates. A metric change alone does not establish causation. |
| What if no chart measures a fix? | Allow examples or a targeted check for a follow-up; attach a chart only when useful. | Whether non-chart follow-ups belong in this feature. This would expand the original existing-chart-only scope. |
| What if evidence is insufficient, nobody is present, or several fixes affect one metric? | Show “Not enough evidence yet,” allow a later check, and explain attribution uncertainty. A due date prompts review rather than forcing a verdict. | Evidence requirements, rescheduling behavior and how scheduled runs surface pending decisions without asking an absent user. |
| What happens after a follow-up is resolved? | Archive completed follow-ups; keep saved views until removed. | Archive access, whether a chart remains pinned, and how active/resolved follow-ups interact with the original five-view cap. |
| What if a saved filter has no matching data? | Keep the view, explain the absence and offer filter changes; do not fail the report. | The nonfatal missing-data behavior is already in the revised baseline. Exact recovery interactions remain design work. |
| How do we know the feature is useful? | Start with voluntary feedback about revisiting views and making follow-up decisions. | Success criteria and how to collect evidence. A local log count is not developer-visible analytics; no telemetry addition has been approved. |

### Where to pick up

Start with one product decision: **should v1 save charts, follow up on changes, or support both?**
If both, decide whether they share one lifecycle or have separate behavior. Then resolve evidence
and review outcomes, followed by archive/cap behavior and success criteria. Review the existing
page placement, schema and acceptance criteria against those answers before implementation.

The draft below remains useful background, but its automatic keep/drop wording, chart-only fix
tracking, `bet` schema and five-view limit are **not a complete implementation contract** while
these questions are open. In particular, acceptance criterion 4 must be revisited before building.

## Original design draft (preserved; subject to the checkpoint above)

## Problem

A user can ask during a review for something extra ("show my Codex restarts"), and the AI can
work it out once. The next review forgets it. Second Look has no place to save a request like
this, and the report rules forbid new markup: `SKILL.md` says "Don't add CSS … use an existing
component or leave it out", and `check_report.py` rejects any `<style>` block that differs from
the template.

Separately, each fix already carries a bet in the log ("track <metric>; keep if <rule>; check
<date>"), but the report shows no single place where the user can watch that metric.

The goal is to let a user say once "keep this in my reports" or "track this fix", and have each
later review show it, with numbers that come from the same data and code as the rest of the
report.

## What exists today

| Part | Where | Relevant behavior |
|---|---|---|
| Profile | `~/.second-look/profile.md` | Free-form key: value lines from the first run. `schedule.py` rewrites `cadence`, so other writers have to keep the file's format |
| Log | `~/.second-look/log.md` | One entry per review, including a `Bets:` line per fix. The next review reads its open fix boxes |
| Collector | `scripts/collect.py` | Fixed JSON. `cube` holds weekly rows by `week`, `source`, `category` and `project` with additive fields: `sessions`, `briefed`, `briefable`, `corrections`, `prompts`, `restarts`, `agent_checked`, `edited`, `usage`, `long_usage` and more (checked in `session_cube`, 2026-11-13). Project filtering is implemented locally; only repository names are retained, never folder paths |
| Template | `report-template.html` | Fixed pages: Overview, Briefs & setup (`part-2`), Skills (`part-3`), Habits & usage (`part-1`), Settings. Habits & usage draws its charts from `CUBE` using `GROUPS` and `READS`, with Time, App, Work and Project filters and `MILESTONES` marking fixes |
| Checker | `scripts/check_report.py` | Takes only the report file. Required ids, page order, identical styles, allowed chips and pills, banned words, cube validity |

`~/.second-look/` survives a skill reinstall, so anything the user saves there carries over to
the next version.

## Proposal

### 1. What a view is

A view is **an existing Habits & usage chart, pinned with a saved filter**. For example:
"Restarts · Codex · second-look". The Your views page draws it with the template's own chart code
from the `CUBE` already in the report. No new metric code, and nothing the AI types in by hand.

The charts a user can pin are the chart ids in the template's `READS` (today: `briefed`,
`corrections`, `restarts`, `retyped`, `refinements`, `checked`, `agentchecked`,
`uncheckedships`, `readheavy`, `skilled`, `repeats`, `unattended`, `setups`, `parallel`,
`sessions`, `longshare`, `starttokens`). Saved filters can use App, Work, and Project. The revised project spec defines automatic
cross-app grouping, stable project identities and user overrides; those revisions are not yet built.

A request that no chart covers (for example "time spent" or "usage by model") is answered in
plain words: which data Second Look doesn't record. Second Look then offers a prefilled Feedback
issue for the user to file. A metric becomes pinnable only by adding a chart in a release.
That's how you choose which requests become part of the product.

### 2. Two ways to create a view

- **The user asks:** "keep my Codex restarts in my reports". The AI finds the chart, shows a
  preview (that chart with the filter, built from this review's data), and saves it after a yes.
- **The user adopts a fix:** the fix's bet already names a metric. When the user agrees to try a
  fix, the AI offers to pin its chart. On a yes, the view stores the bet: what to track, the
  rule for keeping the fix, and the check date. The chart shows the fix's milestone, and on the
  check date the review answers "keep or drop" on that view. The log's `Bets:` line refers to
  the view by id, so a fix and its view are tracked once.

Both paths need a yes, following the "never … without a yes" rule.

### 3. Saved file

Views go in `~/.second-look/views.json`, not in `profile.md`. A structured file can be checked by
a script, and keeping it separate means `schedule.py`'s rewrites of the profile can't damage it.

```json
{
  "version": 1,
  "views": [
    {
      "id": "codex-restarts",
      "chart": "restarts",
      "filter": {"source": ["codex"], "category": [], "project": ["project-second-look"]},
      "asked": "keep my Codex restarts in my reports",
      "created": "2026-11-13",
      "bet": {
        "fix": "Brief before starting over",
        "keep_if": "restarts fall below 10% of sessions",
        "check": "2026-12-11"
      }
    }
  ]
}
```

`bet` is present only for views made from a fix. Project filter values are stable canonical IDs
(the example ID is illustrative), not display names. Resolve merges/renames through the project
mapping; preserve saved views when labels change. A split needing clarification shows an explanation.

- **`asked` is cleaned before saving.** It goes through the collector's existing `clean()` rules
  (secrets, emails and keys removed) and is cut to 120 characters.
- **Bad file.** If `views.json` can't be read or fails validation, the review continues without
  views, the report says so in one line, and the file is left unchanged for the user to fix.
- **Stable chart ids.** A renamed chart keeps its old id as an alias. A removed chart makes its
  views show "This chart isn't in Second Look anymore", with the line to paste to remove the
  view. Views are never dropped silently.

### 4. In the report

Your views is its own page in the sidebar, `#your-views`, placed after Habits & usage and before
Settings. `check_report.py` adds it to `SECTION_ORDER` as optional. The four existing pages
don't change.

- The AI pastes the saved views into a `VIEWS` value at the top of the trends script, the same
  way it pastes `MILESTONES` today. The chart code draws each view from `CUBE`.
- Each view shows the chart's title, its saved filter as plain labels, the user's words in
  curly quotes (from `asked`) and, for a fix, the keep rule and the check date.
- The page has the Time filter only, including All history and custom dates across all available
  history, without a 12-month ceiling. Each view's App, Work and Project are fixed by its saved
  filter. Changing them means changing the view. The default remains 12 months.
- Project names automatically combine across apps according to the project spec; user overrides
  take priority. These filters do not change report-wide findings or fixes.
- Each chart keeps its existing rules: a change needs 10 sessions in each 4-week window, and
  unmeasured values stay "Not measured", never 0.
- At most 5 views. A sixth request asks which view to remove.
- With no views, the page and its sidebar link are left out entirely.
- The template draws the page once with sample views, and `references/design-system.md`
  documents it. Styles change once, in that release, so per-report output still passes the
  identical-styles check.

### 5. Managing views

The AI handles these chat requests:

- "Show my views": lists them, including any that can't be drawn.
- "Remove <view>": confirms first, then deletes it from `views.json`.
- "Change <view> to only Cursor": shows the updated preview and saves after a yes.

The Settings page lists the saved views, with the line to paste to change or remove each one,
so a user reading the report alone knows how to manage them. Each log entry adds one line:
`Views: <n> pinned · <n> tracking a fix`. Second Look has no server, so this log line is the
only record of whether views get used.

Scheduled runs never ask. A view that can't be drawn shows why, and the next review where the
user is present offers the fix.

### 6. claude.ai

Not in v1. On claude.ai, the report leaves the page out and says in one line that saved views
need the local app (Claude Code, Codex or Cursor).

### 7. Checker changes

The numbers come from the chart code and `CUBE`, which the checker already validates, so the
checker doesn't recompute values. It checks the `VIEWS` value: valid JSON, at most 5 views,
chart IDs and filter values have valid structure, and every `bet.check` is a valid date.
Recognized retired chart IDs and saved project IDs absent from the current cube are valid unavailable
states, not fatal errors. Render the specified explanation; reject malformed IDs or unsupported
chart IDs with no known migration/retirement record. Unknown is a display label, not a project ID.

## Acceptance criteria

1. Saving a view writes `views.json` only after a yes, and the preview matches the chart in the
   next report.
2. A pinned chart shows the same values as the matching Habits & usage chart with the same
   filters.
3. A request no chart covers saves nothing and offers a prefilled Feedback issue.
4. Adopting a fix with a yes creates a view with its bet. On the check date, the review asks
   keep or drop on that view.
5. Unmeasured values say "Not measured", never 0. A removed chart shows its explanation.
6. A report with no views has no `#your-views` page or sidebar link and passes the checker.
7. The checker rejects malformed views, unsupported chart IDs without a retirement record, or more
   than 5 views. A retired chart or saved project absent from `CUBE` shows an explanation and passes.
   Renames and automatic merges preserve saved references.
   All history and custom ranges older than 12 months match the main charts using identical filters.
8. Reinstalling the skill keeps `views.json` and its views.
9. Tests: fixtures in `tests/test_report_data.py` for the cases above, and a Playwright case in
    `tests/report-designs.mjs` for the page at 1440, 390 and 320 px in light and dark.

## Decisions (Melissa, 2026-11-13)

1. **Placement:** Your views gets its own sidebar page.
2. **Cap:** 5 views.
3. **The user's words:** shown on each view, in curly quotes.
4. **What a view is:** a pinned existing chart with a saved filter, drawn from `CUBE`. No
   separate metric catalog or `views.py`.
5. **Fix bets:** a fix's bet can create a view. "Track this fix" and "pin this chart" are one
   feature.
6. **claude.ai:** local apps only in v1.
7. **Projects and time (follow-up):** automatically combine matching project names across apps,
   honor user corrections, use Unknown for unavailable membership, and allow all available history
   beyond 12 months. See the revised project spec for backfill and identity requirements.

Project as a filter is a standard report filter for every user, so it has its own spec:
`project-filter-spec-2026-11-13.md`.

## Before building

The installed copy at `~/.claude/skills/second-look` differs from this repo in almost every file
(checked 2026-11-13). Reinstall from the repo first, so that testing on real reviews runs the
current code.
