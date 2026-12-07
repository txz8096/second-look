# Comparing reports across apps

`tests/report-compare.mjs` checks that Second Look gives the same numbers for the same history, whichever app runs the review ("Same evidence, same numbers" in `AGENTS.md`). It needs a report from each app, kept in one folder.

## Where to keep them

Put one round of reports in a dated folder outside the repo:

```
~/Documents/second-look-reviews/cross-app-YYYY-MM-DD/
  claude-code.html
  codex.html
  grok-build.html
  antigravity.html
  claude-ai.html
  chatgpt.html
```

Name each file after the app that made it. The reports hold real project names and prompts, so they stay out of the repo. Don't copy them into `~/.second-look/reports/`: `report_menu.py` lists every report there in the report's "Latest report" menu, and two reports from the same day would share a file name.

## Getting the report out of each app

- **Claude Code, Codex, Grok Build, Antigravity:** a local review saves `~/.second-look/reports/<date>.html`. Copy it into the folder as soon as the review ends, because the next app's review that day writes the same file name. Copy `<date>.evidence.json` and `<date>.candidates.json` with it, renamed to match (`codex.evidence.json`, `codex.candidates.json`): the script then compares the review-window numbers too, and names the app from the candidate record.
- **claude.ai:** the report is an artifact. Download it from the artifact's menu as HTML and save it as `claude-ai.html`.
- **ChatGPT:** download the HTML file it gives you in the chat and save it as `chatgpt.html`. If it only shows the report, ask it for the file.

## Making the round comparable

- Run every app on the same day, with the same skill revision. Second Look counts from the history as it is when the review runs: a session resumed after the first review adds usage, and a skill update can change a definition (revision 112 began counting "it's buggy" as a correction). The script can't tell these apart from a real mismatch.
- A first review and a later one read different windows. The script compares the charts' data day by day over the days both reports cover, so the windows needn't match. The review-window evidence is compared only when both windows are the same.

## Running it

```bash
node tests/report-compare.mjs ~/Documents/second-look-reviews/cross-app-2026-12-08/
```

It needs Playwright and Chrome, like `tests/report-render-check.mjs`. With no path it tests itself on the report scenarios.

What it prints:

- **Text out of place**, per report: a page block the template doesn't have, a text block much longer than any on that page in the template, or profile and log notes outside "Notes for your next review". On claude.ai those notes belong in Settings, folded, because claude.ai has no folder to keep them in; in a local report they don't show at all.
- **Mismatch**, per pair: a number the scripts compute that differs for the same app and the same days: sessions, corrections and the other daily counts by kind of work, the limits week, the log retention setting, and the review-window evidence.
- **Different coverage, not compared**: an app one report read and the other couldn't, or read over other dates. A claude.ai report can't open local logs, and its sample of chats isn't the same evidence as another run's.
- **Judgment differences, not counted as mismatches**: counts the model decides, such as recommendation cards and skill rows. The same app run twice gives different counts.

Wording is never compared. The script exits 1 on a mismatch or text out of place.
