# Report content file

The review writes the report as data: one JSON file holding every piece of text the reader sees. A script places it in `report-template.html`, so every app builds the same report from the same content. You never open or edit the template.

Locally, save it as `~/.second-look/reports/<report name>.content.json`, next to the candidate record. In Antigravity, follow "Saving in Antigravity" in `SKILL.md`. On claude.ai, save `content.json` next to `candidates.json` in the sandbox. Keep it private, like the candidate record.

Check it with:

```bash
python3 scripts/report_content.py <content.json> --candidates <candidates.json>
```

It checks each field's shape and its wording, with the same rules the design check applies to the finished page, and prints each problem with the field it's in (`recommendations.cards[1].summary: has "robust": a banned word…`). Fix the field and run it again until it prints "Content check passed."

`SKILL.md` decides what to write. This file says only where it goes.

## Text

Every field the reader sees is plain text. Never write HTML: the script does the markup, and a tag in a field fails the check. Three marks cover the rest:

| Mark | Example | Shows as |
|---|---|---|
| Habit term | `{{restarts}}` or `{{restarts\|started over}}` | The words, underlined, with the habit's fixed definition on hover. `{{restarts}}` shows the habit's own name. Habits: `briefed`, `corrections`, `restarts`, `rules-retyped`, `long-session`, `checking`, `helper` |
| Name | `` `second-look` `` | Code style, for a skill or project name the design check flags. A project name it wouldn't flag shows as plain text, except on the Skills page |
| Link | `[Recommendation 1](#p-rules)` or `[release notes](https://…)` | A link to a card id, one of `#overview`, `#part-1`, `#part-2`, `#part-3`, `#settings`, `#fix-first`, `#review-schedule`, `#scope-details`, `#trends`, `#limits`, `#automate-next`, or an `https://` page |

Type curly quotes and dashes as characters. A `lead` field is the bold first sentence of a summary or headline; never mark bold yourself.

Prompts (`prompt`) are kept exactly as written, since the reader edits and sends them. Keep each under 1,800 characters.

## When a finding doesn't fit

Every kind of finding the report holds has a field. If a real finding needs something no field holds, such as a new kind of table, leave it out of the content file, never squeeze it into another field. Name it in your closing message. In the Log entry, add a `Not shown:` line at the end for each one, as long as it needs: what you found, its candidate id, and what kind of part it needed.

## The file

```
{
  "version": 1,
  "review": {"date": "YYYY-MM-DD", "platform": "local | claude_ai", "first_review": true | false},
  "overview": {...},
  "recommendations": {...},
  "skills": {...},
  "habits": {...},
  "settings": {...},
  "notes_for_next_review": "claude.ai only"
}
```

The review window, app, model and effort come from the candidate record. Locally, the chart data (`END`, `CUBE`, `SCOPE`, `LIMITS`) and the review schedule come from Second Look's saved runs, so they aren't in this file.

### overview

| Field | What it holds |
|---|---|
| `state` | `full`; `sparse` when there are too few sessions (set `recommendations.state` to `sparse` too); `sampled` only on claude.ai read from a sample with no export |
| `left_out` | The one sentence naming a project, app or kind of session the user left out, or `null` |
| `summary` | `{"lead", "body"}` |
| `follow_up` | `null` on a first review. Otherwise `{"keep": [...], "revise": [...], "drop": [...]}`, each item `{"name", "result", "detail"}`. Leave a group with nothing out, or empty. A `revise` item also has `card`: the id of its card in this report, marked `from_last_review`. The script ends its detail with "See card N", so the detail doesn't name the card. `keep` and `drop` items have no `card` |
| `explore` | For `full`: `{"recommendations", "skills", "habits"}`, the line under each row of "Explore your report". For `sampled`: `{"recommendations", "skills"}`, since the Habits row there is fixed |
| `includes` | For `sparse` and `sampled`: `{"line", "rows": [{"kind", "sessions"}], "note"}`, the "What this review includes" card. `note` may be `null` |

The coverage line under the Overview title isn't a field: the script writes it from the review window (or the first saved session, when the apps kept nothing that old), the charts' last week and the skills check.

### recommendations

| Field | What it holds |
|---|---|
| `state` | `available`; `none` when the evidence was enough and nothing is worth recommending; `sparse` with too few sessions |
| `headline` | `{"lead", "body"}`, for `available` |
| `none_note` | For `none`: the optional sentence on what the evidence showed, or `null` |
| `cards` | The cards, biggest first. The script numbers them |
| `more_to_act_on` | With one or two cards: the true rows of "More to act on", from `fix_first`, `schedule`, `more_sessions`. Otherwise `[]` |

A card:

| Field | What it holds |
|---|---|
| `id` | `p-` and a short name, such as `p-brief`. The candidate record's `card` for each kept candidate |
| `title` | The finding |
| `sure` | `Sure`, `Likely` or `Hunch` |
| `from_last_review` | `true` on a card the last review made that comes back because its row is in `follow_up.revise`; left out otherwise. The card shows the "From your last review" pill, comes after every new card and before `p-retro`, and is never set on `p-retro` or in a first review |
| `apps` | Every app its evidence names, such as `["Claude Code", "Codex"]` |
| `summary` | The two sentences under the title |
| `evidence` | `{"text", "quote", "quote_note"}`. `quote` is one of their own messages, without quote marks, a list of two when a correction needs both, or left out; `quote_note` says what the quote shows |
| `rule_comparison` | For a rule shared by two or more apps: `{"apps": [...], "rows": [{"rule", "has": ["yes" \| "no" \| "unknown", ...]}]}`, one value per app. Otherwise `null` |
| `recommendation` | `{"app", "app_name", "action", "saves", "table", "prompt"}` |

Every suggested routine goes on one card, `p-routines`, titled "Some of your work could start on its own". They are examples, three at most: the card says how many there are, and its `prompt` lists them, one line each, then asks the app to look for more (SKILL.md, "Suggested routines").

In `recommendation`: `app` is `codex`, `claude-desktop` or `copy`, and `app_name` is needed only for `copy` (`claude.ai`, `AI chat`). `action` is the one sentence saying what the app will set up. `saves` is `{"text", "how"}`, with `how` the estimate's working, or `null` for a saving given in words. On the project retro card, `p-retro`, `saves` itself is `null`: that card shows no saving and always comes last (SKILL.md, "Project retro"). `table`, rarely needed, is `{"head": [...], "rows": [[...], ...]}` shown above the prompt, or left out.

### skills

| Field | What it holds |
|---|---|
| `state` | `available`; `none` when the skill folders were checked and hold no skills; `not_included` when no skill files were included; `unreadable` when a folder couldn't be read |
| `state_note` | What was checked (`none`) or which folder couldn't be read (`unreadable`); otherwise `null` |
| `headline` | `{"lead", "body"}` |
| `scan_line` | What couldn't be checked, or `null` when every check ran |
| `fix` | "Skills to fix" rows |
| `look` | "Worth a look" rows |

A `fix` row is `{"name", "skills", "issue", "why", "fix"}`. `name` is the bold start of the row ("release-notes", "23 installed skills"), `skills` lists every skill it covers, `why` is the line under the issue or `null`. The one row for installed skills whose only issue is a source update also has `"update": true`; every other row leaves it out. The script uses it to say "have updates" for those skills, in the note under the heading and in "More to act on", where the other rows read "give wrong information or don’t work", and marks the row `data-update` so the check can tell the summary's two counts apart. `fix` is an inline recommendation, or `{"card": "p-rules", "line": "Recommendation 1 fixes this, with your other career facts."}` for a skill whose fix a card holds.

A `look` row is `{"skills", "issue", "why", "sure", "next"}`. `skills` lists the skills it names, or `[]`, and `issue` names them too. `next` is plain text or an inline recommendation.

The skills named across `fix` rows are the candidate record's `skills.fix`, and those named only in `look` rows are its `skills.look`.

An inline recommendation is `{"app", "app_name", "line", "minutes", "prompt"}`: `line` says what to ask which app, and `minutes`, when known, is how long it takes.

### habits

| Field | What it holds |
|---|---|
| `notes` | The Habits notes, from group id (`clear`, `check`, `delegate`, `automate`, `usage`) to `{"lead", "body"}`. Leave out a group with no note |
| `milestones` | `[{"week": "<a Monday, YYYY-MM-DD>", "label": "<under 25 characters>"}]`, or `[]` |
| `automate` | "What you could automate next": `[{"ask", "count", "recommendation"}]`, with `ask` their request without quote marks, `count` such as "6 times in 4 weeks", and an inline recommendation. Leave out what the `p-routines` card holds. `[]` deletes the block. Always `[]` on claude.ai |
| `limit_recs` | The cards that act on each app's limits: `{"claude_code": [["p-long", "long sessions"]], "codex": []}`. `{}` on claude.ai |
| `scope` | claude.ai only: the sources, as "Data scope" describes |

### settings

Locally, leave `settings` as `{}`: the script reads the schedule. On claude.ai, `schedule` is `null` when the schedule is unknown, `{"state": "on", "summary", "how_to_manage"}`, or `{"state": "off", "runner": "codex" | "claude-desktop" | null}`. With `off`, the suggestion also closes Recommendations and Skills.

### notes_for_next_review

claude.ai only: the profile, then this review's Log entry, as plain text.

## Example

`tests/fixtures/sample-report.content.json` in the Second Look repository is the sample report written this way. A first review with three cards starts like this:

```json
{
  "version": 1,
  "review": {"date": "2026-12-04", "platform": "local", "first_review": true},
  "overview": {
    "state": "full",
    "left_out": null,
    "summary": {"lead": "Your longest sessions carry several phases of work.",
                "body": "Sessions in your second-look project move from exploring options into building and checking the result."},
    "follow_up": null,
    "explore": {"recommendations": "Three recommendations for phase handoffs, research and opening briefs.",
                "skills": "One needs a fix, and it affects only your own sessions.",
                "habits": "How you brief, check, refine and use your apps through Nov 29."}
  },
  "recommendations": {
    "state": "available",
    "headline": {"lead": "Changes to how a task starts and ends can save work in the middle.",
                 "body": "What the AI needs before it begins, and what the next session needs when the work changes phase."},
    "cards": [{
      "id": "p-long",
      "title": "Very long sessions take most of your usage",
      "sure": "Sure",
      "apps": ["Claude Code", "Codex"],
      "summary": "A message in these sessions took about twice the usage of your typical one. Earlier decisions rode along into the next phase.",
      "evidence": {"text": "In the last 4 weeks, very long sessions took about 81% of your Claude Code and Codex usage. On Nov 25, a {{long-session|long session}} moved from planning a page to building it."},
      "rule_comparison": null,
      "recommendation": {
        "app": "claude-desktop",
        "action": "Ask Claude Code to set up a rule that offers a handoff when a phase ends.",
        "saves": {"text": "Saves about 9% of your Claude Code and Codex usage",
                  "how": "Very long sessions took about 81% of that usage. Starting fresh at a phase change could cut about a ninth of it."},
        "prompt": "When we finish a phase and the next one changes what we're making, offer a five-line handoff…"
      }
    }],
    "more_to_act_on": []
  },
  "skills": {"state": "available", "state_note": null,
             "headline": {"lead": "…", "body": "…"}, "scan_line": null, "fix": [], "look": []},
  "habits": {"notes": {}, "milestones": [], "automate": [],
             "limit_recs": {"claude_code": [["p-long", "long sessions"]], "codex": [["p-long", "long sessions"]]}},
  "settings": {}
}
```
