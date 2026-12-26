# Second Look report design system

The source of truth is `report-template.html` (a filled-in sample report).
`scripts/fill_report.py` builds every report from it and the review's content file (`references/report-content.md`), so a review never copies or edits it by hand. The script keeps its doctype and `<html lang>` lines, charset and viewport lines, `<style>` block, font links, logo and scripts
exactly as they are. Without the viewport line, phones render the page at desktop width and shrink the text. It changes only the text, the table rows, the cards and the data values at the top of the trends script (`END`, `CUBE`, `SCOPE`, `MILESTONES`, `LIMITS`).
`scripts/check_report.py` also fails a report whose text uses a banned word, that still has the template's sample data, whose script has a syntax error, whose `END` doesn't match its cube or is the week in progress, whose cube repeats a row, whose summary quotes a metric or has term cards, or whose cube or scope has a source id the script doesn't know. Names and quotes from their own sessions are left out of the word check. It also fails a report if the candidate record is missing or skips an area, a pattern card has no kept candidate, a kept candidate cites too little evidence or a session ID the collector didn't list, `review.window` differs from the dates the collector read, or one card holds kept candidates with no evidence in common. A local review also fails without the collector's saved output (`--evidence`).
`scripts/check_report.py` fails any report whose styles differ from the template.
It also fails content that disagrees with itself: a gendered pronoun or ", not" contrast in the page text, a card whose summary gives a date its evidence doesn't, a hedged session count or one that doesn't match the dates listed beside it, savings lines that mostly give no estimate, skill counts that differ between the Skills page, the Overview, the log and the candidate record, a skill with a prompt in two places, and, on claude.ai, a card that counts more sessions than the review opened in full.
The `<style>` block is one layer, written in page order. Change a rule where it lives; don't
append overrides at the end.

## Tokens

The values below are the dark theme, which is the default. The app bar's switch sets `data-mode="light"` on `<html>`, and `:root[data-mode="light"]` in the template overrides the tokens with shadcn's light neutrals and a darker pink for text and chart series (`--accent` `#B02A55`, `--series` `#D1416B`). `--accent-fill` stays Proof Pink in both, for the logo's underline. Components use tokens only, so a new color goes in both blocks. The choice is saved in `localStorage` as `second-look-theme`.

| Token | Value | Use |
|---|---|---|
| `--bg` | `#0A0A0A` | Page background |
| `--surface` / `--surface-2` | `#171717` / `#262626` | Cards, buttons, menus / neutral fills, tracks |
| `--fg` | `#FAFAFA` | Text |
| `--primary` / `--on-primary` | `#E5E5E5` / `#171717` | Open in <app> buttons, the Review, Behind and Duplicate pills |
| `--muted` / `--faint` | `#A1A1A1` / `#8A8A8A` | Secondary text, labels |
| `--term-quiet` | `#737373` | Dashed underline on chart titles |
| `--line` / `--line-strong` | white at 10% / 15% | Dividers, borders |
| `--accent` | `#F2A7B8` (Proof Pink) | Links and action highlights |
| `--accent-soft` / `--accent-soft-2` | pink at 8% / 28% | Pink panels and their borders |
| `--on-accent` | `#0A0A0A` | Text on pink fills |
| `--p1` | `#FF6568` | A broken or stale skill, high risk. States only |

The neutrals are shadcn/ui's dark theme, written as plain CSS: the report stays one file, so it uses the look and none of the React components. The one status colour (`--p1`) marks states, such as a broken skill. Never use it to grade the user's habits:
changes in their numbers are plain text, and "best" cells are pink, never green or red.
Pink marks the things to act on: recommendation panels, the follow-up group headers, the open question in the sidebar and action counts. Independent chart series and labeled bar rows use pink; stacked categories use the palette below.

**The signature.** Neutral cards with hairline borders hold the findings, charts, panels and tables; headers are never filled. The recommendation in each pattern is a pink panel with a pink hairline. No side stripes on panels.

## Type

Inter for body text and Manrope for headings. Use JetBrains Mono for code and quoted prompts. Headings 700, letter-spacing
-0.025em.

| Role | Size |
|---|---|
| Part title (`.part-head h2`) | 32px |
| Summary (the Overview summary, part headlines and the open chart group's summary all look the same: regular, `--fg`, with the first sentence semibold, 600), section headings | 20px (summaries 17px on phones) |
| Pattern title | 18px |
| Recommendation panel title, chart and panel titles | 16px |
| Card text, tables, tabs, notes | 14px |
| Labels (sentence case, weight 500, muted), code, small notes | 13px |
| Chips | 12px |

Each page summary is a section of its own, 32px under the page title and 32px above what follows (`.opening` on the Overview, `.part-head` on Recommendations and Skills; on Habits & usage, the open question's `.grp-sum`, then the filters). On Skills, the note about folders Second Look couldn't open sits 12px under the summary, as part of it. When a page has no summary (no findings, no skills), its message sits 12px under the title.

Running text, tables, charts and code blocks all use the full column. Pasted text and the automation counts are set in JetBrains Mono; a quoted prompt sits on a neutral rule beside what came of it.

A list of AI apps anywhere in the report separates the names with commas, never middle dots: "Claude Code, Codex, Grok Build, claude.ai".

No uppercase labels. On phones (680px and narrower) the template raises the floor: small text 14px, card body 16px, chart axis text 12px, and buttons, chips and
section toggles at least 44px tall, and Copy sits in the block's left corner, clear of the
contents button. Under 600px, the script turns each table row into a small
card (the first cell leads, a lone chip or pill takes the corner, the rest read "label  value",
aligned for numbers and run in for part 3's words; a table with the `unlabeled` class, like the model table, drops the labels), so nothing scrolls sideways; `prerender.py`
saves those rows, and without either, tables scroll. Without scripts, Copy buttons stay hidden. Charts that didn't move wait behind one
"Show N more charts" button. The template's styles already do this, so a report gets it by keeping
them.

## Radii

6px tooltips and the chosen filter · 8px buttons, inputs, sidebar links, the data coverage card, code blocks and the filter track · 10px recommendation panels · 14px cards, tables and the report menu ·
fully rounded chips.

## Page structure, in order

An app bar, a sidebar and one page at a time, from the "Compact App Bar" designs (Nov 6, 2026). Scripts off, every page shows in turn and the links still work. A page change moves keyboard focus to the main area (`#main`) so the next Tab starts in the new page; the main area never draws a focus outline, whether the reader used the mouse or the keyboard. Links, buttons and other controls keep the 2px pink outline on keyboard focus.

1. App bar (64px, stays on screen): the sidebar toggle, the logo and an "Early access" chip (a neutral outline pill, hidden on phones at 680px and narrower, where the bar is full) on the left; the report menu (`#report-menu`, a `details` that works with scripts off) the Feedback button (`#report-issue`, which opens the feedback popover; with scripts off it's a link to GitHub Issues) and the light and dark switch (`#theme-btn`, hidden with scripts off) on the right. The menu shows "Latest report" or "Earlier report" with this report's date, and opens a scrolling list of every saved report, newest first, with the latest marked. `scripts/report_menu.py` writes the list between the `report-menu` comments, using relative links, and switching reports stays on the same page. With one report, or on claude.ai, it's a plain label. Phones (680px and narrower) show only the month and day, so the bar fits. The sample report's earlier dates are plain text, since it has no other reports to open.

   The feedback popover (`#fb`, titled "Help us improve") opens below the bar, 480px wide on desktop and full width less 16px gutters on phones. It starts with the six chips (Something broke, A recommendation missed, Hard to understand, An idea, Something I liked, Something else), a note asking "What would you like to share?" and the screenshot zone, with Send off until a chip is picked. Each chip then asks its own questions: a section menu for all but An idea and Something else (Overview, Recommendations, Skills, Habits & usage, Settings; it starts on the page the reader is on), and a note that's optional for the first three and required for the rest. The screenshot zone takes a pasted, dropped or chosen image; a thumbnail with Remove replaces it. Nothing is sent until Send. While sending, the button reads "Sending…"; when the inbox confirms, the popover shows "Thanks, it's sent". If it fails, the draft stays, the error says why and the button reads "Try again", which resends the same draft id so the inbox never gets two copies. Closing keeps the draft until it's sent. A claude.ai artifact can't reach the inbox, so a report delivered there has no popover, and its Feedback link opens GitHub Issues.
2. Sidebar (`#side`, 256px; a drawer at 900px and narrower): Overview, Recommendations, Skills, Habits & usage, Settings, with no numerical counts or badges. While Habits & usage is open, its item turns plain (no pink) with a chevron pointing down and opens into the five questions (`#habit-questions`), indented under a left rule, 13px, 36px tall (44px on phones); the open question is pink on the soft pink fill. On other pages Habits & usage is a plain link. On desktop it stays pinned below the app bar and fills the available viewport height, with the footer at the viewport bottom. On phones the drawer fills the available viewport height with the same footer, over a 50% black scrim that dims the page below the app bar; tapping the scrim closes the drawer. Short viewports allow the navigation to scroll within its own area. Settings contains Review schedule and Report sources. The latter holds the session history timeline and app-specific Add export or Replace export disclosures. Overview and Habits & usage link to the timeline. When opened through these links, an arrow-only back link to the left of Report sources restores the originating page, scroll position and link focus without resetting filters. Give the arrow an accessible name, “Back to previous view”. Hide the back link when Settings is opened directly. The sample controls update the preview summary. Generated reports direct users to the app that owns the schedule. With no schedule, Review schedule shows a muted “Recurring reviews are off” under its title, then a suggestion in the recommendation panel (`.try-schedule`): “Try a recurring review”, the pink saves line, Frequency and Run reviews in, Open in <app> with a note that nothing is set up until the reader says yes in that app, and View prompt. The two choices write the prompt and pick the app; the prompt isn’t a text box. While reviews are off, Recommendations and Skills each end with the same suggestion (`.schedule-end`), under a section heading of their own (“Keep the recommendations coming” and “Catch skills as they fall behind”) and without the saves line, followed by a muted line linking to Settings. With a schedule, or when it's unknown, neither page shows it. The compact footer (`#side-about`) contains an underlined Report sources link, “Removed detected secrets” with a tooltip on hover or focus, and About Second Look. Settings keeps the source-reading and redaction explanation under “How sources are read”.
3. Overview (`#overview`): "Report Overview" as the `h1`, the standalone summary paragraph (20px, plain words, no metric values, opening with one semibold (600) takeaway sentence, four or five sentences for a full review, one or two for a thin one): how the person worked this period and the one thread that connects the biggest findings, anchored in a named project or kind of work, with no next steps or recommendation titles, since the pages below carry those, “What you use AI for” (weekly session counts stacked by kind of work for the last 13 complete weeks, from the report cube, with a link to Report sources in Settings; when an app deleted its older logs inside those weeks, a dashed, lightly hatched panel names the app and the date over the empty weeks, or under the bars when fewer than six are empty and always on phones, with one primary "Keep a year of logs" button and a muted "Opens Claude Code to change one setting" while Claude Code keeps fewer than 365 days; under 600px the 13 bars fit the card and every third week keeps its date, ending on the latest), "Following up on your last review" (`#last-cycle`, one card per decision, one folded row per recommendation; only after a review with logged recommendations), then "Explore your report", one row per page. Each row is one link: the page name, one line on what it holds and a pink arrow, with no link label repeating the page name (approved Dec 7, 2026). "More to act on in this report" on Recommendations uses the same rows. On phones the arrow stays on the right.
4. Recommendations based on your AI sessions (`#part-2`): headline (what most of the recommendations come down to, by the summary's rules), then pattern cards
   (`article.icard`), each ending in its recommendation panel with Open in <app> in the panel's head.
5. Keep your skills current (`#part-3`): summary (`p.headline`, sized like the Overview summary: how many skills were checked and need a fix, with installed skills that only have updates counted apart, who the broken ones affect, what most of them have in common, then a line saying where the table starts), scan line naming only what couldn’t be checked, "Skills to fix" (`#fix-first`, a `.sec-note` under the heading saying these are confirmed wrong or broken, or, when the table holds the row of installed skills with source updates, that they have updates, every fix an inline recommendation in its row, with the same editable prompt; no pink panels below the table), "Worth a look" (a `.sec-note` saying none are confirmed broken, rows surest first, its other fixes and next steps as inline recommendations; on screens wider than 600px both tables keep their header row pinned under the app bar). No list
   of every skill: the page holds only what to fix or watch, and the scan line names any check
   that couldn’t run.
6. How your habits are changing (`#part-1`, last despite its id): the page title is the open question
   (“How your habits are changing” with scripts off), then `#trends`: the open group shows its summary (32px under the title and 32px above the filters), with a sentence or two placing the change in their work, keeping the whole summary within five sentences (where it concentrates, a likely driver or a habit worth keeping, never a next step) when available,
   the filters and its charts (see "Chart groups"). Session-backed notes appear in the default view. Active filters recalculate observations and any suggested experiment from the visible data. Under the filters, hovering or focusing View report sources opens a
   360px card, "Report sources" over one line per app with the same report-wide date or status as Settings.
   These lines stay the same across all five views and filter selections. Escape dismisses the card,
   and the link goes to Report sources in Settings. On the usage question's page, "5-hour limits in the last week" follows (see "5-hour limits").
   `scripts/prerender.py` saves the drawn charts, bars and tables into
   the file and marks the section `data-static`, which hides the filters and shows a note.
   The script clears the mark, sets `data-live` and redraws with live filters. With neither
   mark (scripts off, nothing prerendered), the section shows one line, "Open this file in a
   browser to see the charts", and hides the empty filters and tables.

## Chart groups

Decided Oct 30, 2026 from three prototypes. The automation group was added Nov 1, 2026.

- Charts sit in five groups, one per question: "Am I explaining what I want?", "Am I checking
  the work?", "Am I handing off the right work?", "Am I automating repeat work?", "Where does my
  usage go?". One group shows at a time; the questions in the sidebar under Habits & usage switch it,
  and the page title becomes the open question (decided Nov 19, 2026, over answer cards, underline tabs
  and a picker in the title).
- A group whose charts have no data under the current filters is hidden (sidebar question and panel), and
  one muted line under the charts names it and gives the true reason: its charts need Claude
  Code or Codex, the Work filter leaves it out, or too few sessions. If every group is empty, all stay.
- The first group with data opens first. Inside a group, the charts for habits that differ since
  the last report come first, slips before gains, and the rest wait behind "Show more charts".
  With nothing that differs, the first chart shows.
- The open group's summary has two parts, each under a quiet label (14px, medium, muted).
  "Since your last report on <date>": one bold sentence naming at most two habits that differ,
  then a table (Habit, "Since <date> · N sessions", "Before · N sessions"), habits that differ
  first and in semibold, the Before column muted, dividers between rows and none after the last.
  The numbers are the collector's `since_last_report`; the page works out none. The Time filter
  doesn't change this part, and an App, Work or Project filter hides it. "Overall, <dates in
  view>": the overview. On a first review, fewer than 7 days after the last report, or with fewer
  than 10 sessions on either side, only the overview shows, without a label. Where the review wrote no overview for the view (another time range, or a filter), the page writes one sentence about up to three of the group's habits, in the group's own order, each as a phrase after "you": "Over the last 6 months, you briefed 47% of your new work, …". It never lists chart names with numbers. The report compares nothing else: no 4-week window
  against another, on any page. "How you use each app" shows levels over the dates in view.
- Each chart is a card: title (with its card), definition line, then the plot. Nothing under the
  plot says which way the line moved. A chart with no line has only its reason.
- Time, App, Work and Project are always visible. App, Work and Project use single-select dropdowns, defaulting to All apps, All work and All projects. Project lists every saved project display label (project_label, falling back to the legacy name) by descending session count, followed by Unknown for missing and legacy project metadata. Canonical IDs are filter values, never the user-facing label. Matching names across verified local sources combine automatically; user grouping overrides take priority. Time uses a 142px dropdown with 4 weeks, 3 months, 6 months, 12 months and Custom range (From/To). Keep the controls, Clear and right-aligned session count in one desktop row where space permits. The button reads "Clear" (accessible name "Clear all filters"); the button inside the no-match message keeps "Clear filters" because it sits away from the filter row; View report sources follows underneath. Phones keep Time/count together, then wrap App, Work, Project and Clear with 44px targets. Clear is disabled in the report default selection. Presets apply immediately; custom dates apply together only when valid. Dismissal discards drafts and restores focus. Keep app/work/project selections when time changes. Use the collector's nested daily totals for partial weeks; legacy weekly-only rows require complete weeks and an explanatory validation message. Never prorate weekly history.
- The time filter opens on the range the data covers: 3 months, 6 months or 12 months. All history shows every saved week; longer history still opens on 12 months.
- Every chart fills its card: the script sets the viewBox from the card's width and redraws when the page's width changes, so text and height stay the same.
- The since-your-last-report sentence takes its words from `READS` (what the measure did, never why) and says "The rest is about the same as before." when that's true. Without a written note, the overview is the group's `opens` line, then each chart's value over the dates in view.
- The handing-off group pairs its one line chart with "What you handed off": static bars (`.brow`, no filter) sharing the card's rows.
- Any other group with an odd number of charts draws its first one full width, so the grid has no hole, from 744px, where two columns fit. Plots in a row
  share a top and a baseline; a single column keeps no blank rows for that. A chart marks one point, its latest value, with a dot and the number alone.
- Each line is a 4-week running value (`ROLL` in the script). Its last point is marked with a
  dot and its value, even when that one week is a gap in the line. The value label touches the ring, in whichever spot has the least
  in its way, so it can't drift onto another part of the line. A rate with fewer than 5 sessions under it in a window leaves
  a gap, and the tooltip says too few sessions rather than none. Untested changes shipped has the same
  floor as Tested by the AI, because both count sessions with code changes.
- No table has a Change column. A count under 10 keeps its decimal. A comparison since the last
  report needs 10 sessions on each side, overall and under each habit.
- Named milestones are quiet solid hairlines from one common top. Unnamed ones are fainter and
  stop below the label row. The group's first chart names them all; the others name only the
  latest, and tooltips name any of them. Dashed lines and hatching mean only
  one thing: data Second Look can't see. When an app deleted the weeks before a chart's line starts, the
  hatched weeks carry a dashed-underlined label ("Claude Code deleted earlier weeks"). Hovering,
  focusing or tapping anywhere over those weeks or the label opens a surface-coloured card with the date,
  the reason and the Overview chart's "Keep a year of logs" button; Escape closes it, and under 900px
  it opens along the bottom edge. On a first review that read the most recent sessions only, the same
  label and card mark the weeks before its first day as not read ("Earlier sessions not read",
  "Sessions before Oct 5 weren’t read"), with the words to ask for them and no button. The Overview
  chart shows no panel for those weeks, because the section right under it says what wasn't read.
- That same first review gives every page (Overview, Recommendations, Skills, Habits & usage, Settings)
  one section, `.older-end`: an h3 "This report covers only your most recent 1,240 sessions",
  then a pink `.try` panel holding a two-part bar (unread sessions in `--term-quiet`, read ones in
  `--series`, widths in proportion to the two counts), "Not read yet" and "In this report" with their
  counts and dates, one line that gives the reason and the action ("Your first review stays short so
  it’s ready in a few minutes. Read your older sessions for the whole year"), and Open in <app> for the
  app the review ran in with a muted note beside it. An app with no link gets "Copy prompt"; when the
  review app is unknown the panel gives the words to ask and no button. On the Overview the section
  sits inside the "What you use AI for" card, under the chart, because the chart is what the unread
  weeks leave short. On every other page it is the last thing on the page. It takes the place of the
  recurring-review suggestion on Recommendations and Skills. Print keeps the bar and drops the button.
- Coverage is said once under the group summary ("These charts count Claude Code and Codex
  only.", or "Output checking counts all your apps. The others count only Claude Code and Codex."), in muted text, never yellow.
- "Am I automating repeat work?" ends with "What you could automate next" (`#automate-next`):
  one row per repeated request, most repeated first, with the request in quotes, the count in
  plain text ("6 times in 4 weeks") and the recommendation as an inline recommendation (see "Pattern card"). The script moves the block into
  that group. Delete it when there are no repeats. Requests on the suggested routines card (`#p-routines`) have no row here.
- "Where does my usage go?" is followed by "5-hour limits in the last week" (`#limits`). See "5-hour limits".
- Without scripts (prerendered), every group shows in turn with its question as a heading.
- Phones: the questions sit in the sidebar drawer with the rest of the navigation.

Rejected: boxed question tiles above the summary (Nov 19, 2026: they took room above every chart, and the sidebar already says where you are); full-width charts drawn by scaling a fixed viewBox (the axis text doubles); a fixed set of three groups (empty groups hide instead). Earlier: a chip row with
one group at a time and a repeated question heading (the chips gave
no reason to pick one and showed nothing new on opening); every chart visible in work-stage
order with a jump bar (still a long scroll, and some charts fit more than one stage); counts
of slipping, improving and steady charts on the tiles, and the value and change on each chart
and summary row (too much to read before the first chart).

## 5-hour limits

Decided Nov 24, 2026. A section of its own with its own title and dates, because one week suits it and the review period suits the
tables below. No filters: the ones above don't change it, and a second set would compete with them. Its title is level with "Activity
since your last review", and the script draws it from `LIMITS` on the usage question's page only.

- One sentence answers first: how often each app's 5-hour limit filled up, and when if the hits share a day or part of the day.
- One card per app whose limit filled up that week: title, a heat map (7 days by 6 times), a legend, one line of what it
  shows. No definition lines (the author removed them Nov 24, 2026): the legend
  and the line under it say what the cells mean, and the table's label says it for screen readers. It's a real table with day and time headers. Each value is printed in its cell, and one pink scale mixes `--series` into
  `--surface-2` from 10% to 85%, so the text keeps 4.5:1 in both themes. Cells are 40px tall with 4px gaps.
- Claude Code cells are shares of its usage, shaded against the week's busiest cell; an ink tag, "Limit", marks a hit. Codex cells are
  how full the limit got, shaded against 100%; the tag is "Full". An empty Codex cell means no reading, which
  isn't proof Codex was unused, so the legend says "No Codex reading".
- Under them, one breakdown card per app (share bars), side by side where two fit, with a link to each recommendation that covers it.
- When a hit is saved but its logs are gone, the sentence still counts it and says the heat map isn't shown. Missing data never draws as 0%.
- A week when neither limit filled up is one sentence with no heat map. With no Claude Code or Codex, the section hides.
- Phones: the heat map scrolls sideways in its card, keeping the day labels in view; the keyboard can reach it.

Rejected: a filter for the section; one combined heat map (each app has its own limit); a 3-hit minimum (a week can have one hit worth
seeing); showing it on all five question pages.

## Pattern card

A number in a pink circle, the recommendation's number; title; one how-sure chip, then the apps as plain muted text on the same line, separated by commas ("Claude Code, Codex, claude.ai"), so the chip sits in the same place on every card; then a full-width, left-aligned `.ic-summary` paragraph, with no "What happens" label. Its two sentences explain the behavior in more detail than the title without restating it. A native `details.ic-evidence` row labelled "Evidence" starts collapsed beneath the summary. Its top divider and chevron follow the existing folds; omit its bottom divider before the action panel. Inside, the evidence is one `.ic-ev` block with no inner heading and no "Why it matters" group, because the savings line in the recommendation panel already states the impact. Keep supporting prompt quotes inside evidence. When a shared standing rule applies to at least two apps the person uses, add a separate collapsed `details.ic-rule-comparison` row immediately below evidence in `.ic-disclosures`. Use the same 44px minimum target and the divider between rows. Omit the comparison for one-app recommendations and findings without a shared rule. Its summary is a keyboard-operable target at least 44px tall, and printing includes the evidence and restores the reader's disclosure state afterward. Then the recommendation
in a pink panel (`section.try`). Its head (`div.try-head`) holds the text (`.try-text`) on the left and the Open in <app> button on the right, top-aligned, 16px apart; on a panel too narrow for both, the button wraps under the text. The text is one sentence saying what the app will set up and one pink line saying what it saves, (`.try-saves`). Quantified estimates have a dotted underline and show their working on hover or keyboard focus (`.term`, `.term-card` and `.saves-how`). The card opens beside the estimate on wide screens and below it on narrow screens. Print shows the working inline. Below the text, show the prompt in a collapsed "View prompt" fold with Copy in its corner. With scripts the prompt becomes an editable text box (`textarea.prompt-edit`, styled like `pre`) with a muted note under it: "You can edit this prompt before you copy or open in <app>." ("…before you copy it." on a panel that only copies), or once changed "Edited. Copy and Open in <app> use your version." ("Edited. Copy uses your version.") with a Reset link. When an edit passes 1,800 characters on a panel that opens an app, the note turns `--fg` and says how many characters over it is and offers the paste fallback ("126 characters too long to open in Codex. Shorten it, or use Copy prompt and paste it into a new Codex session."), and the open button reads "Copy prompt" and copies without opening the app until the prompt is short enough again. Edits are kept in that browser; print shows the prompt as plain text. A status line (`.fix-status`, muted, hidden while empty) sits under the saving in `.try-text`. The one action is "Open in <app>" (primary fill, the app from `data-app-name`, such as "Open in Codex"), 36px tall, 44px on phones; there is no Decline. States: once opened, the status says "Sent to <app>…" and the open button reads "Open <app> again"; `data-app="copy"` shows "Copy prompt" in place of the open button. Without scripts the actions stay hidden and the prompt stays read-only. Print opens the prompt and hides the actions. Keep one entry app per panel. For a shared rule, the prompt names the relevant destinations and scope, includes the exact rule, and asks for a verified outcome or a manual paste step for each app. Every prompt asks the app to show the change and wait for a yes. Preserve per-task
steps such as starting a fresh session, and disclose any inaccessible settings or unverified model switch
in the prompt. Folds inside cards all look the same: a row between hairlines with a chevron, pink on hover.

An inline recommendation (`section.try.try-inline`) is the same panel for a short recommendation inside a table row or list row: no pink fill, border or padding, and no saves line. Its head holds one line saying what to ask which app ("Ask Claude Code to reinstall your mermaid-diagrams skill.") with the status line under it, and the open action beside them, 16px apart and level with the first line. Tables are already dense, so the open action is a link, not a button: `--accent`, 14px, weight 500, underlined 4px below, no fill or border, `--accent-strong` on hover, with a 44px tap target. On phones (680px and narrower) it sits under the line, so the line keeps the full width; in a wider cell too narrow for both, it wraps under the line. Under the head sit the "View prompt" fold with no top divider and the editable prompt. Use it for every prompt in "Skills to fix", "Worth a look" and "What you could automate next" that doesn't get its own panel.

For rules saved instead of repeated, include both retyping and waiting for extra AI replies in the
saving. Give a minute estimate only when the durations are supported or the assumptions are stated;
otherwise name the benefit and say total time saved isn't measured.

## Recommendation review

"Following up on your last review" sits in cards that scale with the number of recommendations. Each decision is a `.last-group`: a plain-text pink header ("Keep doing these", "Try more" or "You can stop these"), without a heading icon, then one `details.last-fix` per recommendation. A closed row shows the recommendation's name and one short result ("Too soon to tell, 2 weeks in", "You used it more: 11% to 18%", "Not tried yet. Now only for long prototypes"); the sentence on what changed is in the fold. Name what a percentage measures and which apps it covers in the result or its expanded explanation. All recommendations start collapsed. Groups sit side by side and take the full row when alone.

## Habit terms

Habit names carry a dashed underline, quieter on chart titles
(`--term-quiet`). Hover or keyboard focus opens a card that says how the habit is counted.
Everyday words such as session, model, test, ship and skill get no card. It's pure CSS, so it works in viewers that block scripts; the script only
keeps the card on screen and lets Escape close it.

```html
<span class="term" tabindex="0" aria-describedby="def-briefed">Briefed starts<span class="term-card" role="tooltip" id="def-briefed">…</span></span>
```

In prose, wrap the first mention of each habit once inside a card body. Skip the summary and part headlines, and skip a term the sentence already defines. Wrap the words the sentence uses, even when they aren't the habit's name: "corrections",
"Claude misread you only six times", "start with a real brief". Metric column headers in tables carry a card too (`def-<habit>-tools`, `def-<habit>-work`). Skip other headings, table cells and
chart text (each chart carries a short definition line, and its title opens a card from `METRICS` in the template script). One card per habit per section, so a
paragraph never shows the same card twice. Ids are `def-<habit>-<section>`, for example
`def-corrections-rules`, and must be unique. Cards work inside `p`, `dd` and `th`.
Use these definitions word for word:

| Term | Definition |
|---|---|
| Briefed starts | Your first message gives at least two of three things: the goal, the background, and what done looks like. Example: “Add a pricing table for freelancers. Match the current cards. Done when it fits on a phone screen.” |
| Corrections | Messages that fix a misunderstanding, like “no, I meant…” or “that’s not what I asked”. Counted per 10 messages you send, so busy and quiet weeks compare fairly. |
| Restarts | A new session that opens with mostly the same request as one from the last two days, in the same app. It usually means the first try went off track. |
| Rules retyped per week | A rule typed by hand, like “use tables” or “no filler”. If you type it more than once, it belongs in the saved instructions of every app you use. |
| Long-session share | Share of your usage from very long sessions, about a novel’s worth of text or more. Each message there makes the AI re-read the whole session first, so they use up your limit fastest. Starting fresh between tasks lowers it. Claude Code and Codex only. |

Chart titles carry their own cards, in `METRICS` in the template script.

## Chip labels (and nothing else)

- How sure, for patterns, recommendations and skill findings alike: Sure · Likely · Hunch. Each opens a
  one-line meaning on hover or tap.
- Other state pills: High · Medium · Low.
- The app bar's "Early access" chip, fixed in the template
- "From your last review", a neutral outline pill (`pill ok carried`) after the how-sure chip on a card the last review made and this one brings back
- Chip weights: Sure, Likely and Hunch share one neutral fill (`--surface-2`, `--fg` text); the word says how sure. High uses a red outline.
- Chip size: 20px tall, 12px text, 8px side padding, the text centred by a flex box with a 1em line height.

## Removed on purpose (don't bring back)

Numerals before part titles · goals box and "Personalize goals" · slot labels (Change now,
Practice, Explore) · "How sure" rows in cards · "How we know this" · "How we'll know it
worked" · Expand all / Collapse all · "sample data" chips · bullet dots in chips · divider
lines between cards inside a part (dividers only between major sections) · "Review N" line
above the summary · the at-a-glance table and the "Start here" line (the summary does that job) · thesis and "Three moves" summary · the "More metrics"
dropdown · the value and change line in chart headers · "Compare the fixes" and the separate
"What the <date> review will check" fold · app
pills · uppercase labels · the "What your charts say" label · group-tile
blurbs · the header tagline · impact pills in "Skills to fix" · the "Your plan until <date>" panel (each recommendation lives in its Try block) · "Try next" (a feature worth trying is a recommendation) · section taglines that restate a heading · a "How sure" column whose rows all match ·
pink side stripes on panels · filled table headers · Keep, Revise and Drop pills (a bare "Keep" didn't say what to keep; group headers do) · diffs in skill fixes · "Start with the X
chart" · "Higher: … Lower: …" under charts · the word "cycle" · "What each trend covers" (now
inside Settings → Report sources) · the "Habits over the last year" heading · the "Skills you wrote" and "Skills you installed from others" lists and their status pills (the Skills page holds only what to fix or watch).

Use dividers between expandable rows and list or table rows. Omit the divider after the final row. Keep the enclosing border when the list sits inside a bordered container.

## Chart palette and data access

Use as few colors as the information needs, within one chart and across a chart group. Labeled bars in separate rows, such as “What you used AI for,” and independently labeled single-series charts use pink first (`--chart-pink`, `#e6308a`). The shared `--series` token is `--chart-pink` in the dark theme and `#D1416B` in the light theme. Habit trends, category/app share bars, helper-agent breakdowns and coverage marks all use it. Row labels, chart titles and values identify what each mark represents; no category legend is needed for these independent marks.

Use more hues only when overlapping or stacked categories need differentiation, with clear legends or direct series labels. Overview's stacked activity chart gives each kind of work its own hue, so thin segments stay distinct: coding orange, design green, writing gold, research sky blue, planning violet, advice rose, and other gray. No two kinds share a hue family, and pink stays out of the mapping so it keeps meaning a single series. Filtering or missing categories never shifts those assignments, and its legend uses the same mapping.

The available `--chart-*` palette is orange `#c44601`, green `#5ba300`, gold `#e3b505`, sky blue `#56b4e9`, violet `#8f5bd6`, rose `#cc79a7`, gray (`#d4d4d4` in the dark theme, `#525252` in the light theme, so it shows on both surfaces) and pink `#e6308a`. Text on a fill is white on orange, violet and the light-theme gray, and black on the rest. Use only the colors that serve a differentiation purpose. They are chart fills, not status grades or replacement brand colors. Use solid fills with the original chart shapes and spacing. Do not add outlines, hatch patterns, shadows or line underlays to the marks. Coverage retains its neutral unavailable-history treatment and a matching pink Data legend.

Overview stacked activity charts show a compact tooltip on hover, keyboard focus or tap: week, total sessions, and directly labeled category counts. Use the existing neutral surface, text, border and radius tokens; no extra category colors are needed in the tooltip. Keep it within the viewport, allow hovering over it, dismiss with Escape or an outside tap, and toggle it with tap or Enter/Space. Overview has no **View chart data** disclosure. Its equivalent table remains visually hidden for screen readers and becomes visible in print. Across all chart types and screens, do not add a persistent **View chart data** link or disclosure by default. Add separate data access only when a clear user need calls for it; keep essential values accessible through direct labels, accessible tooltips or equivalent screen-reader data. All tables have captions and row and column headers; disclosed tables retain keyboard access and their own horizontal scroll area. Missing data remains missing; do not turn it into zero. `scripts/prerender.py` preserves these tables and the activity chart in script-blocked reports.

The colors are not independently certified for every pairing: essential graphical boundaries need 3:1, ordinary text 4.5:1, and category identity must have a non-color cue. Solid fills do not meet every surface or adjacency threshold. Keep the readable data-table alternative: it conveys the same categories, dates and values without requiring the graph or its colors to be distinguished. This does not mean the fills universally reach 3:1. Under simulated red-green color blindness the stacked palette's closest pair is coding orange and design green; coding is always the bottom segment and the legend follows the stack order. Run `scripts/check_chart_palette.py` and verify the rendered light/dark, narrow and filtered states, plus simulated deuteranopia and protanopia, before changing the palette.

## Conditional report states

The default sample keeps its supported summary, activity chart and all three Overview
destinations after an export update. A new snapshot recomputes them; it omits duplicate import
confirmation. The skills destination is not replaced with coverage.

Verified absence of saved skills sets `#part-3[data-skills-state="none"]` and uses the built-in
`.skills-empty` component: explanation, optional relevant repeat-work link, three benefits,
Explore skills (skills.sh and Anthropic skills), then one optional authoring guide. Resource
rows reuse `.dests` / `.dest`, have dividers between rows and an enclosing border. The benefit
reads “Reuse across AI apps”; setup and support vary by app. Delete sample skill results
and replace the scope line with measured facts. Not-included and unreadable skill
files use their own honest copy, without claiming verified absence.

A Recommendations page with one or two cards shows `.briefs-more` under them: the heading "More
to act on in this report" and the Overview's `.dests` list, one `a.dest` row for each of Skills
to fix, Recurring reviews and More AI sessions that applies, with dividers between rows and none
after the last. It stays `hidden` with three or more cards and is never shown in the "none" or
"sparse" states.

`#part-2[data-findings-state="none"]` uses `.briefs-empty` for adequate evidence with “No
recommendation this time.” and a link to trends. Remove sample cards. Sparse evidence sets
`data-findings-state="sparse"` and uses
`.briefs-sparse`: "No recommendations yet because of limited sessions.", View report sources, the sample
report banner (`.sample-callout`: "See a report with more history" and a filled accent "View sample
report" button, the page's one noticeable action), then "Add more AI sessions from different sources" with two groups: "Apps on this computer" (one
row per local app, read automatically) and "Web apps" (step 1, download an export; step 2, add it
in Claude Code, Codex or Grok Build). The Overview's `data-history="sparse"` shows the same sample banner
and section under "What this review includes", in place of the chart, follow-up
and destinations. It's a scope-specific limit, not a claim that everything is good. No session evidence produces no findings report.
Locally it produces the data check instead (`fill_report.py --data-check`, `data-history="no-sessions"`): the
Overview, named "Data check" in the sidebar and the app bar, is titled "No new sessions for <window>" and shows "What Second
Look checked" (each source's state over the window), the same sample banner and the same "Add more AI sessions from
different sources" section. Recommendations, Skills and Habits & usage leave the sidebar; Settings stays. Only offer a skills check when readable saved skill files exist.
Keep examples separate. When a source read fails, Report sources shows a measured source
count and recovery disclosures on affected rows. Draw recorded weeks over the existing
unavailable-history treatment. Latest included session dates come from parsed records.
A claude.ai review with no export sets the Overview to `data-history="sampled"`. Its sessions
were sampled through chat search, so there is no weekly history. The "What this review includes"
card (`.overview-sampled`, the same `.review-includes` parts as the sparse Overview) replaces
"What you use AI for": the count, source and days, one row per kind of work, then "Add your
claude.ai export to see trends" with a link to Habits & usage. The coverage line stays
and names the sampled days. Habits & usage keeps its sidebar link, with no questions under it,
and shows one explanation (`.habits-sampled`) in place of its head, filters, charts and tables:
"No trends in this review" with the reason at headline size, the sample-report banner, then
"Add your full history" in two numbered groups built from the sparse result's parts
(`.add-sessions`, `.as-list`, `.as-row`): each web app's export steps, then where to start the
new review, "On claude.ai" and "On your computer", each with its request to copy. Its Overview
row reads "No trends in this review, because it read a sample. See how to add your full
history." Report sources drops the tracks, axis and legend and
lists each source with a left-aligned status ("24 sessions sampled · Mar 31 – Dec 3" with Add
export, "Not readable here", "Export needed"); "How sources are read" shows its claude.ai text.
Never show an empty chart, filter row or table in its place.

Filtered-empty states show the count outside the selection above the filter row. The
row’s Clear button resets the selection. A supported current rate keeps its latest-value marker
when there is nothing to compare it with.
