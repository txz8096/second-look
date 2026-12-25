# Card selection script: scope (MEL-242)

Status: proposal, not started. Nothing here is built, and no code, test or `SKILL.md` line changed. Written 2026-12-23 from `main` at `a86202f1` (v0.21.0). Lane: Needs the author.

Reading time: this section and sections 2 to 5 take about ten minutes. Section 1 is the rule table, to look things up in.

## The short version

Today the model decides which recommendation cards a report keeps, which apps each card names and what it saves, by reading prose in `SKILL.md` (1,941 lines, 173,667 characters). `check_report.py` (1,700 lines, 45 commits since Nov 25) then fails the report when a decision breaks a rule someone has already seen broken.

Of the 30 card rules listed below, a script can decide 15 from the collector's numbers alone, 8 need the model, and 7 are unclear. Three of the unclear ones are unclear because the rule has no number yet, or has two.

The proposal: a new script, `select_cards.py`, makes the 15 number decisions and writes them down before the model writes any card. The model still finds the patterns that counts can't find (corrections, repeat work, goals), reads the sessions, and writes every word. It no longer chooses kept or dropped, the apps, `already_done` or a usage saving for the cards the numbers decide.

What this does not fix: two models reading the same corrections samples can still group them differently. The script makes the decision the same once the findings are the same. The eval in section 3 measures both halves apart, so we can see which one a miss came from.

## 1. Every card rule today

"Script" means the collector's saved output already holds the numbers. "Model" means it needs reading sessions or files. Section names are from `SKILL.md`; function names are from `scripts/check_report.py`.

### Which findings become candidates

| # | Rule | In SKILL.md | In check_report.py | Who can decide | Why |
|---|---|---|---|---|---|
| 1 | Each strong signal gets a candidate, kept or dropped with its number: long sessions, limits filled, flagged corrections, briefed starts under half, lookups, light sessions on the strongest model, unchecked ships | "What they keep correcting", closing paragraph | `strong_signals`, `signal_problems` | Script | All are collector fields. **The two copies disagree:** see decision 3 |
| 2 | An area the collector has data for is read, never marked `not_available` | "4. The report" | `area_problems` | Script (that data exists); Model (the reading) | |
| 3 | A corrections group is kept when it came back 3 or more times across at least 2 sessions | "What they keep correcting", step 4 | none for the group; `strong_signals` only counts flagged samples | Model, then Script | The model groups by what was corrected, in any wording or language. Once it gives the group's sessions, the 3-and-2 line is arithmetic |
| 4 | A repeat request gets a card when it is P1; ordinary work that changes each time is dropped | "3. Repeat work" | `openers_reviewed` must be above 0 | Model | Whether two requests are the same task is a reading |
| 5 | A goal worth retrying on a new model: 3 or more sessions across at least 2 weeks | "3. Repeat work" | none | Model | Same reason |
| 6 | The project retro card appears only when `retro.py` lists a project; it is `p-retro`, area `retro`, always last | "Project retro" | `candidate_problems` (#184) | Script | `retro.py` already decides it for every app |
| 7 | A model-mix card when light sessions on the strongest model take 5% of usage or more; none when no model has a known level | "Match the model to the job" | `strong_signals` (`LIGHT_SHARE_MIN`) | Script, after the model confirms two samples were simple | `usage.strongest_light.over_line` is the answer |
| 8 | A usage finding shows only when it is a tenth of usage, there is a change to make, and the next review can check it | "Usage" | none | Script (the tenth); Model (the other two) | |
| 9 | A delegation card when sessions crowded with lookups take a tenth of usage or more | "Delegation" | `strong_signals` (`READ_HEAVY_MIN`) | Script | `delegation.read_heavy_usage_share` |
| 10 | An over-trust card "when the evidence supports it" | "Over-trust" | none | Unclear | No line says how much evidence. `agent_checks.unchecked_ships` above 0 is the nearest number |

### Kept or dropped

| # | Rule | In SKILL.md | In check_report.py | Who can decide | Why |
|---|---|---|---|---|---|
| 11 | Drop a card when more than half the sessions already do the thing | "Only cards that hold up" | `candidate_problems` (`already_done`, #119) | Script | The collector has both counts for briefing and verification. Today the model copies them in; the Dec 3 Codex report wrote `null` and passed with 84 of 97 already doing it |
| 12 | A kept candidate cites two sessions or one metric block; cited sessions exist and fall in the review window | closing paragraph of "What they keep correcting" | `evidence_problems`, `candidate_problems` | Script | The check's own comment says it: it shows a session exists, never that it supports the claim. That part stays with the model |
| 13 | Drop the delegation card when the long-session card is kept and its own saving rounds to 0% | "Delegation" | `usage_saving_problems` (#197) | Script | `delegation.lookup_carry_share_without_long` |
| 14 | Drop a usage card under a tenth of usage once three cards with a clear saving are kept | "Only cards that hold up" | none | Script | Needs each card's saving as a number, which rule 24 covers only in part |
| 15 | Never keep a card to reach a count; never raise a candidate under its line to a Hunch card | "Never fill the page" (#168 removed the opposite rule #119 added) | none; `tests/test_card_count_rule.py` checks the wording only | Script | A script that applies the lines can't fill the page. Nothing enforces this today |
| 16 | A Hunch card stays only when it is quick to try and the risk reaches work other people see | "Only cards that hold up" | none | Model | |
| 17 | When an instruction file already holds the rule, recommend another form or drop the card | "Check the rules they already have" | `existing_rule_problems` | Model | Matching a rule "in any wording or language" is a reading. The script can keep checking what follows from it |
| 18 | Too few sessions: no cards, the sparse state | "Data scope" | none. `tests/report-little-history.mjs` lists it as known gap `A-made-up-card` | Unclear | No number says how few. Open since S2 (Dec 10). Script, once there is a number |
| 19 | A recommendation marked "Try more" last time gets its card again; "keep" and "drop" ones don't | "From your last review" | `carried_problems`, `report_content.py` | Script | The last review's follow-up names them. Whether a recommendation was tried is judged there, before selection |
| 20 | Third review in a row with the same finding: recommend a structural change | "From your last review", "Log" | none | Unclear | The count would come from `log.md`, which is model-written prose |

### Which apps a card names

| # | Rule | In SKILL.md | In check_report.py | Who can decide | Why |
|---|---|---|---|---|---|
| 21 | A card names an app only when that app's sessions show the habit | not stated as a rule; only the error message says it | `card_app_problems` (#194), for briefing and verification only | Script | The all-history run counts both per app |
| 22 | Apps on every other card (corrections, repeats, long sessions) | not stated | none | Unclear | No rule exists. A script could take them from the apps of the cited sessions, since every evidence ID starts with its app. See decision 5 |
| 23 | A usage saving names the apps it covers; only Claude Code and Codex log usage | "Saving time and usage" | none | Script | |

### Savings

| # | Rule | In SKILL.md | In check_report.py | Who can decide | Why |
|---|---|---|---|---|---|
| 24 | The delegation saving is `lookup_carry_share`, or the `_without_long` number beside a long-session card, as a whole percent | "Delegation" | `usage_saving_problems` | Script | The only saving with one written formula and a collector field |
| 25 | The long-session saving | "Usage" gives what to say, no formula | none | Unclear | I found no single formula in `SKILL.md`. Unequal saving estimates across apps were item 1 on the Dec 4 eval's to-fix list and are still open |
| 26 | The model-mix saving is the light share times the price gap | "Match the model to the job" | none | Unclear | The price gap is looked up online at review time, so two apps can get two numbers |
| 27 | A time saving is the card's count times what each one cost, with the assumption stated | "Start from the card's own count" | `saves_problems` checks the wording only | Model | The count comes from the model's own grouping for most cards |
| 28 | Two cards never claim the same sessions' saving twice | "Count each session's saving once" | delegation beside long sessions only | Script for that pair; Unclear for others | The collector has no overlap number for long sessions and the model mix |

### Merging and order

| # | Rule | In SKILL.md | In check_report.py | Who can decide | Why |
|---|---|---|---|---|---|
| 29 | Merge two candidates with one cause and one fix; a merged card's candidates share sessions; one problem gets one fix across cards and the Skills page | "Merge cards with one cause and one fix", "One problem, one fix, one place" | `merged_card_problems`, `skills_problems` | Model (same cause, same fix); Script (shared sessions, list agreement) | |
| 30 | Order: biggest saving first, carried cards after new ones, Hunch after Sure and Likely, retro last; "More to act on" with one or two cards | "Saving time and usage", "One or two cards" | `more_to_act_on_problems`; card order is unchecked | Script for groups and "More to act on"; Model for ranking minutes against a share of usage | |

Not in the table, because they are about wording and stay the model's: the how-sure chip, titles, summaries, evidence text, prompts, the saving's phrasing.

**Count:** Script 15 (1, 6, 7, 9, 11, 12, 13, 14, 15, 19, 21, 23, 24, and the script halves of 2 and 8 counted once each), Model 8 (3, 4, 5, 16, 17, 27, 29, 30), Unclear 7 (10, 18, 20, 22, 25, 26, 28).

**What the 13 past fixes map to:** #194 is rule 21. #197 is rules 13 and 24. #119 is rules 11 and 15, and #168 is rule 15 again. #184 is rule 6. #125 and #130 are rules 1 and 2. #127 is rules 12 and 29. So 8 of the 13 landed on rules a script can decide. #108 wrote rules 11, 28 and 29 as prose, with no check behind them. #114, #131, #145 and #185 are about wording, the Skills page, or how `SKILL.md` is read, and this proposal would not have prevented them.

## 2. Where the line goes

**New order of work in a review**

1. `collect.py` runs as today.
2. The model reads the samples and writes `findings.json`: only the patterns counts can't find (rules 3, 4, 5, 17, 29). Each entry gives the area, one line on the pattern, the session IDs it opened, and for corrections how many times and in how many sessions.
3. `select_cards.py` runs. It writes the candidate record's decisions.
4. The model reads the sessions behind each kept candidate and writes the content file. `fill_report.py` builds the report as today.

**What `select_cards.py` takes in:** the review-window collector run, the all-history run, `retro.py`'s output, the last review's candidate record (for carried cards), and `findings.json`.

**What it writes,** for each candidate: `decision` and a `reason` that gives the number; the card id; `apps`; `already_done`; for a usage card, the saving as a number with the fields it came from; the card's group in the order (new, carried, retro); and for the page, the state (`available`, `none`, `sparse`) and the "More to act on" rows. These are the fields of today's `candidates.json`, plus `apps` and the saving. The file keeps its name and place, so the audit trail stays one file.

**What stays the model's job:** finding patterns in what people wrote; opening sessions and confirming they show the pattern; the how-sure chip; whether two findings share a cause and a fix; reading instruction files for a rule that already exists; every sentence, prompt and saving phrase; ranking within a group.

**What the model may still change:** it may drop a candidate the script kept, with a reason, when the sessions don't show the pattern. It may not keep one the script dropped, add an app, or change a number. `report_content.py` refuses a content file whose cards or apps differ from the selection. This is decision 2.

**What happens to `check_report.py`:** the checks for rules the script decides shrink to one comparison (the report matches the selection). They stay as a guard for hand-edited and older reports. The Python that holds each line moves into one module both scripts import, so a line exists once.

**What a user would see change**

- Nothing in the design, the page layout or the wording rules.
- Which cards appear can change. The lines apply every time, so some reports lose a card the model would have kept: a card most sessions already follow, a helper-agent card beside a long-session card, a card under its line. I can't say how often without the baseline in step 3.
- The apps on a briefing or verification card come from the counts. A card that today says "Claude Code, Codex" may say only "Claude Code".
- Two apps reviewing the same history show the same number-decided cards with the same apps.
- The sample report stays as it is if its sample candidates pass the script unchanged. Step 2 tests that. If they don't, that is a sample change for you to approve.

## 3. The check that catches the repeats

**The eval case:** one collector output goes to two apps' models. For every pair of runs from different apps, the set of kept cards matches, and each kept card names the same apps. A batch that breaks it exits 1 and names the card and the two runs, the way S3 does for numbers.

**What `tests/cross-platform-eval.mjs` has today:** it runs each app on the same synthetic history and gates on S3 (`tests/same-numbers.mjs`): every script-computed number matches, labels match, and the two apps share at least 8 of the 11 planted patterns by majority vote. It counts kept candidates, cards and traps kept per run and prints them in `summary.md`. It does not fail on them, and it never reads a card's apps.

**What the case needs that isn't there**

1. **An answer key per fixture.** `tests/eval_fixture.py` says which patterns are planted. It needs, for each, whether a right review keeps it and which apps its card names, plus the traps that sit under a line.
2. **A way to say two runs kept "the same card".** Card ids and titles are the model's. Number-decided cards can carry an id the script assigns. Model-found cards have to be matched to a planted pattern by their cited sessions, which the eval already does for kept candidates.
3. **A gate on the kept set and on apps,** beside the number gate, with two lines: exact for number-decided cards, and a looser one for model-found cards (decision 6).
4. **A tier with no model.** Frozen collector outputs and frozen findings go to `select_cards.py`, and a test asserts the selection. One fixture per past miss: the app without the habit (#194), helper agent beside long sessions (#197), a third card under its line (#168), `already_done` left null (Dec 3). It runs in `run-report-checks.mjs` and uses no quota. This is the tier that catches a repeat before a real report does.
5. **The same collector file for both models,** saved once per batch. Today each run runs the collector itself.
6. **A second app that can run.** The fill-script proposal recorded on Dec 6 that Codex's default model refused the eval and `gpt-6-luna` was out of quota until 2027-01-03. I did not recheck that today.

## 4. Steps, each shipping alone

Sizes are CLAUDE ESTIMATE, in changed lines including tests.

| # | What ships | Size | Lane | Why it stands alone |
|---|---|---|---|---|
| 1 | The lines in one place. Move the constants and the number-only decisions (rules 1, 9, 11, 13, 21, 24) out of `check_report.py` into one module it imports. Same checks, same results. Add the four no-model fixtures from section 3, item 4, asserting what the check says today | 250–400 | Auto-merge by the rules (refactor and tests; no report or wording change) | Nothing a user sees changes. It also shows in one file every line "we chose", for decision 3 |
| 2 | `select_cards.py` for the number-decided candidates only. It writes their rows; the model copies no number by hand; `check_report.py` fails a record that disagrees. One paragraph in `SKILL.md` | 500–800 | Needs the author | Model-found cards work as today |
| 3 | The eval gate: answer key, kept-set and apps comparison, shared collector file. A baseline batch on today's skill, then one after step 2 | 250–400 plus quota | Auto-merge (tests only); the batch needs your go-ahead for quota | Measures before and after |
| 4 | `findings.json` and the script's lines for model-found candidates (3-and-2, two sessions, apps from cited sessions, merged cards share sessions). The script now writes every decision | 500–800 | Needs the author | Depends on what step 3 shows |
| 5 | Remove from `SKILL.md` the prose the script now owns, and shrink the matching checks to the one comparison | 300–500, mostly removals | Needs the author | Ends the period with two copies of each rule |
| 6 | Savings for long sessions and the model mix, and overlap between them. Needs new collector numbers | not sized | Needs the author (changes what a number means) | Optional; rules 25, 26, 28 |

Order: 1, then 2 and 3 in either order, then decide on 4 to 6 from the eval result.

**Risks**

- A wrong line is now wrong in every app the same way. Four of the lines in `check_report.py` are marked "a line we chose". That is also the point: one place to fix.
- If the model may drop a script-kept card, apps can still differ on those cards. The eval will show how often.
- Between steps 2 and 5 the rules live in both `SKILL.md` and the script. Stopping after step 2 leaves that in place.
- `check_report.py` changes about ten times a week. Step 1 moves code that open fix sessions may also touch, so it should land when none is open.
- Rule 21 reads `agent_checks`, the count MEL-243 is adding tests for. Step 2 should wait for MEL-243.
- An older install keeps following its own `SKILL.md` until it updates. Nothing breaks.

**What it would not do**

- Make two models find the same corrections, repeats or goals.
- Check that a cited session shows the pattern.
- Change the report's design, wording rules, card parts or the number of cards allowed.
- Cover claude.ai's number rules: there is no collector there, so only the findings lines (step 4) apply.
- Touch the Habits comparison (MEL-244) or the untested-ships count (MEL-243).
- Cut a release.

## 5. Decisions that are Melissa's

1. How far to go: steps 1 to 3 now and decide the rest from the eval (recommended), all six, or none.
2. When the script and the model disagree, who wins. Recommended: the model may drop a card with a reason; it may never keep a dropped one, add an app or change a number.
3. Which line is right where the two copies disagree: `SKILL.md` asks for a candidate at a tenth of usage in long sessions, any limit hit, and any unchecked ship; `check_report.py` asks at half of usage and 3 limit hits, and has no line for unchecked ships.
4. How many sessions are too few for any card (rule 18). Open since S2.
5. Apps on cards with no per-app count (rule 22). Recommended: the apps of the sessions the card cites.
6. The eval's pass line for model-found cards: stay at 8 of 11 shared, or stricter. Number-decided cards would be exact. **Decided 2026-12-25: 10 of 11.**
7. Whether a card the script drops is still named anywhere a user reads, or only in the private record as today.
8. Which second app proves the result, if Codex still can't run the eval.
