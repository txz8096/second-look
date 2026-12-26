## Layout

This repo holds two things. The skill lives in `plugins/second-look/skills/second-look/`, starting from `SKILL.md`, and `install.sh` installs it. The website lives in `src/`, built with Next.js and deployed to GitHub Pages. The Next.js notes below apply only to `src/`.

## Asking the author questions

Ask one question per message. When several decisions are open, ask the one that blocks the most work, wait for the answer, then ask the next. Don't end a reply with a numbered list of questions. Give a recommended answer with the question when you have one. When the answer is a number the author may not know offhand, give a typical range and say where it comes from, measured or estimated.

## Keep every surface in step

A change that affects what Second Look does, says or looks like is finished only when every surface below agrees with it. Before you report work as done, check each surface the change touches, update the ones that drifted, and name any you left and why. In the same pass, fix or report any other drift you see on those surfaces.

The product is the source of truth: `SKILL.md`, the scripts and `report-template.html`. Marketing follows it. If a surface promises something the product doesn't do, change the copy or raise it with the user. Never leave the promise in place, and never add product behavior just to make the copy true.

| Surface | Where | Notes |
|---|---|---|
| Skill | `plugins/second-look/skills/second-look/SKILL.md`, `references/design-system.md`, `scripts/`, `install.sh` | The `description` in the `SKILL.md` frontmatter is also marketing copy |
| Report template | `plugins/second-look/skills/second-look/report-template.html` | Also the sample report: `src/app/sample-report.html/route.ts` reads this file and serves it at `/sample-report.html`. No second copy exists, so never add one |
| Landing page | `src/components/`, metadata in `src/app/layout.tsx` | `Hero.tsx` links to `/sample-report.html` through `public/sample-report-preview.png`, a hand-kept screenshot of the report's Overview: retake it when the Overview changes. `Faq.tsx` is a hand-kept copy of the README FAQ and doesn't update itself |
| GitHub README | `README.md` | Repeats the tool table, schedule table, install steps, privacy and FAQ |
| GitHub About box | Outside the repo. Read with `gh repo view --json description,homepageUrl`, change with `gh repo edit` | Ask before changing it, because it's public |
| Plugin listings | `plugins/second-look/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | |
| Release zip | `second-look.zip` on the latest GitHub release, linked from the README's claude.ai install | Holds a copy of the skill from release day. See "Shipping" |
| Word list | `GLOSSARY.md` | The report's words and the ones to avoid |

Scenario previews live only in `tests/report-scenarios.mjs`. Run `node tests/report-scenarios.mjs` to generate them in a temp folder. Never move the previews into `src/`, `public/`, or the skill folder. The live sample report stays the single full-history sample.

The `tests/*.mjs` checks drive a browser through Playwright, which `npm ci` installs as a dev dependency. They launch the Google Chrome already installed on the machine, so `npx playwright install` isn't needed; set `SECOND_LOOK_CHROME` to use another Chrome binary. `SECOND_LOOK_PLAYWRIGHT` still points the checks at a Playwright module somewhere else.

To check a generated report without opening it by hand, run `node tests/report-render-check.mjs <report.html>` (no path checks every scenario): it screenshots each page to a temp folder, fails on browser errors, empty charts or tables and a date in the tab title, and says whether the installed skill in `~/.agents/skills/second-look` is behind the repo.

To check "Same evidence, same numbers" across apps, run `node tests/report-compare.mjs <folder>` on one report from each app: it lists numbers that differ for the same app and days, sources the reports covered differently, model-decided counts that differ, and text out of place. `docs/cross-app-reports.md` says where to keep the reports and how to get one out of each app. `tests/cross-platform-eval.mjs` holds a batch with runs from two apps to the same rule as acceptance scenario S3 and exits 1 when it breaks; the rule and the comparison live in `tests/same-numbers.mjs`, and `tests/report-same-numbers.mjs` tests them. The same batch must also keep the same cards: for each pair of runs from different apps, the cards a script decides match and name the same apps, and the runs agree on enough of the cards the model finds (10 of 11, the line the author set; `--card-line 11/11` sets another). That gate lives in `tests/same-cards.mjs`, reads the answer key in `tests/eval_fixture.py`, and `tests/report-same-cards.mjs` tests it with no model. For an app whose quota can't pay for a whole review, `--cards-only` runs just the card-choosing step (`tests/cards-only.mjs`): every run gets one saved collector output, the rows `select_cards.py` printed, the list `routines.py` printed and the parts of `SKILL.md` that decide cards, and the card gate judges what it keeps. Claude Code, Codex and Cursor's command-line agent (`--configs cursor:default`) run it from the command line; `--manual` sets it up for an app with none. It doesn't show that a whole review in that app keeps the same cards.

To check that a model applies the principles-file rule (`SKILL.md`, "One principles file"), run `node tests/principles-eval.mjs`, or `--models sonnet,opus` for one run each. It gives the card-choosing step a synthetic history with one project per case (`tests/principles_fixture.py`) and fails when a project gets a principles file it shouldn't, or misses one it should. It uses subscription quota, so `run-report-checks.mjs` doesn't run it.

To check that a scheduled review finishes unattended (acceptance scenario S5), run `node tests/scheduled-run.mjs`, and `node tests/scheduled-run.mjs --update fails` for the path where the update download fails. It sets up a throwaway home with recurring reviews on and a newer Second Look waiting, runs the daily job's command headless with Claude Code, and exits non-zero when an item of the pass line fails. It uses subscription quota, so `run-report-checks.mjs` doesn't run it, and it doesn't cover a real launchd run.

These must match everywhere they appear:

- The product name, always title case: Second Look. Paths, commands and the skill id stay `second-look`, and the wordmark artwork stays as drawn
- The one-line description: "Second Look reviews your AI sessions across your apps, finds recurring patterns, and makes recommendations to try."
- The supported tools, and what each one reads and can do
- The report's part names, sections and what a finding contains
- Review cadence and time windows
- Install commands
- Privacy claims
- Sample data that appears on more than one surface

## Fix lanes

The `triage-and-dispatch` skill reads this section when a test run or a report turns into a list of fixes. Each fix runs in its own session and belongs to one lane. Judge by what the user ends up reading or seeing, not by which file changes.

**Needs the author.** The fix changes any of these:

- What Second Look says in the chat: its messages, questions, options and closing lines, including the wording in `SKILL.md` that the model repeats to the user
- How the report looks or reads: layout, copy, charts, part and section names, what a card contains, how many cards appear, the words in `GLOSSARY.md`
- What a number means: its definition, time window, denominator, unit or the rounding shown
- The landing page, the README or any other surface in "Keep every surface in step"

Build it, then hand it over with the `review-brief` skill. It merges when the author says to. When a user would notice the difference between two reasonable answers, ask the author which before building.

**Auto-merge.** Everything else: crashes, wrong command flags, a script that reads or counts wrongly against an unchanged definition, a missing or weak check in `check_report.py`, install and schedule bugs, tests, refactors. The fix session merges its own pull request without waiting for the author when all of these hold:

- The Python tests (`python3 -m unittest discover -s tests -p 'test_*.py'`), every `tests/report-*.mjs` that runs without a local service (`node tests/run-report-checks.mjs` runs them back to back, times each and stops any that runs past 3 minutes), `npm run lint` and `npm run build` pass. Name any test you skipped and why
- A test fails before the fix and passes after it. If the fix has none, add one
- The diff changes nothing listed under "Needs the author", and "Keep every surface in step" asks for no copy change on another surface
- For a calculation, the checks in "Same evidence, same numbers" pass

If one doesn't hold, the fix moves to "Needs the author". When unsure which lane a fix is in, it needs the author. After an auto-merge, post what changed and the check results on the Linear issue. An auto-merge never includes a release.

## Same evidence, same numbers

Second Look runs in several apps, and a user who reviews the same history in two of them should get the same numbers. A number in the report or the chat comes out the same for the same evidence, whichever app and model run the review.

- Scripts compute the numbers. Where the model has to estimate, `SKILL.md` gives one formula with named inputs, and every app uses it
- Each number has one definition and one implementation. Code that differs by app only reads that app's history; it never calculates differently
- When apps record different things, the report says what each number covers. It doesn't fill the gap with a guess
- A fix to a calculation changes that one shared place, and adds or updates a fixture test that asserts the number
- A fix that changes what a number means is in the "Needs the author" lane

## Shipping

Ship changes to `plugins/second-look/skills/second-look/` or `README.md` through a pull request against `main`, never a direct push. List the changed files in the description, and merge only when the author says to. The one exception is a fix in the auto-merge lane (see "Fix lanes"), which merges once its conditions hold. Before pushing anything else straight to `main`, say which files will go.

`second-look.zip` packs everything under `plugins/second-look/skills/second-look/`. Only changes in that folder can make the release zip out of date.

When shipping changed skill contents, increment the integer in the skill’s `revision.json` and describe a concrete user benefit. Several fix sessions can be open at once, so set the integer last: rebase onto `main` right before merging and take the next number. This manifest lets reviews detect changes on main even between tagged releases.

Pushing `report-template.html` updates the live sample report even without a release. A push that touches none of the paths in `.github/workflows/deploy-pages.yml` (a README-only change, for example) runs no deploy, which is expected. When you report a ship, state in one line, as a fact and without asking, whether that folder differs from the latest release tag (`git diff --name-only <tag> HEAD -- plugins/second-look/skills/second-look/`), so the author can see what the next release will carry.

## Data visualization design practice

Use as few colors as the information needs, within one chart and across a group of charts. Directly labeled bars in separate rows and independently labeled single-series charts generally use one color. In Second Look, prioritize pink for these charts; reuse the existing pink chart token. Use additional hues when they help readers distinguish overlapping or stacked categories, with a clear legend or direct series labels. Keep categorical assignments stable where colors carry that meaning. Do not add outlines, hatch patterns or line underlays to separate chart colors.

Do not add a persistent “View chart data” link or disclosure to every visualization by default. Add separate data access only when a clear user need calls for it. Keep essential values accessible through direct labels, accessible tooltips or equivalent screen-reader data. This applies across chart types and screens.

Show one existing canvas preview for a proposed visual change, then apply it to all matching screens after the author approves. The pink-first direction is approved and applied across the launched canvas page. The report source uses the same pink-first rule; keep the canvas, template, design guidance and release zip in step when changing it.

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
