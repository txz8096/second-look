# Saved acceptance checks

## 2026-11-28 — Open in <app> button

- [ ] Every recommendation and skill fix panel's primary button reads "Open in Codex" or "Open in Claude Code" to match its `data-app-name`; `data-app="copy"` panels read "Copy prompt".
- [ ] After a click the button reads "Open <app> again"; Decline and Undo still work.
- [ ] No panel has a line explaining what the button does.
- [ ] The prompt note reads "You can edit this prompt before you copy or open in <app>." ("…before you copy it." on copy-only panels); after an edit it reads "Edited. Copy and Open in <app> use your version." ("Edited. Copy uses your version.").

## 2026-11-15 — Rule savings include response waits

- [ ] All five `#part-2 .try` sections contain one `.field pre` with a working Copy control; their prompt text matches the approved canvas design.
- [ ] `#try-rules .try-saves` says it saves retyping about 7 instructions a week plus the extra AI replies, and explains that total time saved isn't measured.
- [ ] `#plan .plan-saves` for `#try-rules` says "Retyping and waiting for extra replies"; the report contains no "5 minutes a week" or "under a minute each" savings claim.
- [ ] At 1440, 1280, 720, 375 and 320px in dark and light, the savings line, explanation and plan row wrap inside their containers; the Copy control and plan-to-recommendation navigation still work.
- [ ] On production, follow the landing page's report link, open Recommendations, and check both savings locations and the explanation. Served HTML matches the committed template; no uncaught browser errors occur.

## 2026-11-13 — App and Project filters

- [ ] Run `python3 -m unittest discover -s tests -p 'test_*.py'`: all eight synthetic data tests pass.
- [ ] Run `tests/report-designs.mjs` with Playwright: desktop/phone dark/light, exact dates, legacy data, reset and project intersections pass.
- [ ] At `/sample-report.html#part-1`, `#f-source`, `#f-cat` and `#f-project` each have an associated label; the last `#f-project option` is Unknown when missing-project rows exist.
- [ ] Unknown stays last even when it contains more sessions than each named project; legacy rows remain counted.
- [ ] At 1440, 1280, 720, 375 and 320px, `.filters.scrollWidth <= .filters.clientWidth` and the document does not overflow horizontally; at mobile widths, select targets are at least 44px tall.
- [ ] Select Project, App and Work, then change Time: selections persist; counts, charts and tables use the project. Switching all five Habits tabs preserves the same count and filter selection.
- [ ] The filter row’s Clear button (`#f-reset`) restores All projects, All apps, All work and the default Time, including from a no-match result.
- [ ] On production, cold-load `/second-look/sample-report.html#part-1`, choose Unknown, then clear; no uncaught browser errors occur. Served HTML matches the committed report template.
