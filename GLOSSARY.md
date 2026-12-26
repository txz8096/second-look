# Second Look

Second Look reviews how a person works with AI apps and tracks their habits over time. These are the words its reports use.

## App

An AI product where you work, such as Codex, Claude Code or Grok Build (formerly Cursor; call it Grok Build). A tool call is an action an assistant takes, such as reading a file. A helper agent handles a task in a separate session.

## Session

An exchange with an AI, from your first message until you start a new session. Use “session” consistently in reports, product copy and guidance. Source-format names such as `conversations.json` and `conversation_search` keep their original spelling.

## Project

A group of sessions associated with recorded project or workspace information. Verified local folders
in Claude Code, Codex and Grok Build qualify without Git; worktrees use their main repository.
Matching names combine across apps unless the user separates them. Stable IDs preserve identity;
display labels may change. Full paths are not retained. **Unknown** means usable project information
was unavailable, including unresolved older history; it does not mean the session had no project.
A report writes a project's name as Second Look records it, in plain text, and calls it a project: "your second-look project".
_Avoid_: Rewording a project's name into a kind of work ("general Claude work") or another name ("Second Look sessions" for the second-look project)

## Usage

**Usage**:
How much of what a person's plan allows a session or request used, weighted so re-reading cached history counts for less than new input or output. The one word for it. A percentage of usage says whose usage over which period: "about 6% of your Claude Code usage since Jul 19".
_Avoid_: Allowance, quota, window usage, metered usage, cost, spend, token cost, tokens

**Estimate**:
A number Second Look works out from counts in the logs, such as usage or time saved. A report writes it with "about" and rounds a percentage to a whole number. One number keeps one label everywhere in a report.
_Avoid_: Measured usage, the collector's estimate, a decimal on an estimated percentage (79.9%), calling the same number measured and estimated

**Sessions with usage logged**:
The Claude Code and Codex sessions whose logs record usage. Usage numbers cover only these.
_Avoid_: Measured sessions, metered sessions

**Doing the work**:
Usage spent reading, thinking and writing for what the person asked.
_Avoid_: Productive usage, shipped, finished

**Re-reading long sessions**:
Usage spent re-reading a session's history once it passes the long-session line.
_Avoid_: Overhead, bloat, waste

**Long-session line**:
The session length past which re-reading counts separately. It is a setting Second Look chose. No measurement says quality drops there.
_Avoid_: Context limit, bloat threshold

**Starting context**:
Everything loaded before the person's first message in a session: the app's own instructions, the skill list, connectors and instruction files.
_Avoid_: Baseline, system prompt, overhead

**Typical session**:
The person's own median session in a review period. "High" and "low" in a report always mean against this or against their last review, never against other people.
_Avoid_: Average user, benchmark, norm

**Usage finding**:
A finding backed by usage evidence, placed inside the report part it belongs to. Usage has no section of its own. It shows only when there is a change the person can make, the next review can check it, and the thing involved accounts for at least a tenth of their usage, or 5% for light sessions on the strongest model.
_Avoid_: Token report, token effectiveness, usage section

**Long-session share**:
The share of a person's usage that came from sessions past the long-session line. The one usage number tracked over time.
_Avoid_: Bloat rate, overhead share

**Usage breakdown**:
The split of usage into doing the work, re-reading long sessions and redoing work. Shown for an app in a week its 5-hour limit filled up, over the windows that filled.
_Avoid_: Ledger, token ledger

**5-hour limit**:
How much an app lets a person use in a 5-hour window. Claude Code logs when it refuses a request, so a report says the person hit the limit. Codex logs how full the limit is, so a report says it reached 100%. Each window counts once. The one word for the limit; the 7-day one is the **weekly limit**.
_Avoid_: Five-hour limit, usage limit, allowance, window, quota, rate limit, session limit, blocked (for Codex), "the app pauses you" or other wording that hides which limit filled

**Redoing work**:
Usage on replies the person corrected in their next message.
_Avoid_: Rework, waste

**Lookups**:
The file reads and searches the AI runs in a session. A page says "file reads and searches" at its first mention. "Sessions crowded with lookups" had 25 or more in the main session, where a helper agent could have done the reading.
_Avoid_: Lookups (for quick questions; say quick question), tool calls, reads

## Sessions and counts

**Session count**:
How many sessions a set holds over one window. The same set and window shows the same number everywhere in a report. A measure that counts a smaller set names it with the number: "32 of your 463 Claude Code and Codex sessions with usage logged".
_Avoid_: A second, different total that also reads as "your sessions"

**Evidence**:
The counts, dates and examples behind a finding, written in the reader's words. It says what happened, such as "printed thousands of lines of test output", with at most two numbers in a sentence. A count is exact and matches any list beside it, and one session has one date everywhere.
_Avoid_: Log lines, prompt counts, tool runs, work abbreviations the reader didn't write (PR, CSS, CI), "at least 5" beside six listed sessions

**Sessions listed**:
On claude.ai, the sessions the past-chat tools returned as titles, dates and summaries. They support counts, dates, kinds of work and topics.
_Avoid_: Sessions read, sessions read from summaries (for a finding about what happened inside a session)

**Sessions opened**:
On claude.ai, the sessions Second Look read in full. Every finding about what happened inside a session counts these only, as "9 of the 24 sessions opened".
_Avoid_: A sample (without the number), a count scaled up to the sessions listed ("about 30 of your 200 sessions")

**Saved history**:
The sessions the apps kept on the computer. Its first day is the first saved session, and the report gives one start for it: the Overview's coverage line ("from Jun 22 to Dec 11. Your apps kept nothing older.") and the Habits page ("Your saved history starts on Jun 22, 2026") name the same day, and so does the chat. When an app has sessions only since the last report, or only before it, Habits still counts it and names it: "Codex has sessions only since Nov 16." or "Grok Build has no sessions since Nov 16."
_Avoid_: One app's earliest day given as the history's start ("Claude Code logs only go back to Jul 19"), a year-long window that starts before anything was saved, source coverage, periods

**Most recent sessions**:
What a first review reads when the past year holds more than 1,000 sessions: the most recent 1,000 and at least the last 8 weeks, starting on a Monday. The report gives the number it read and the first day: "your most recent 1,240 sessions, from Oct 5".
_Avoid_: Stage 1, a partial review, a sample (that is claude.ai's), "the last 1,000" when more were read

**Older sessions**:
Sessions from the past year that a first review left unread. The count is approximate, so it takes "about". Every page of that first report has a section headed "This report covers only your most recent 1,240 sessions", in the chart card on the Overview and at the end of the other pages: a bar with "Not read yet" and "In this report", then "Your first review stays short so it’s ready in a few minutes. Read your older sessions for the whole year" with Open in <app>. The reader adds them with that button or by asking Second Look to "read my older sessions", which builds one report for the whole year and keeps the first report's recommendations as they were.
_Avoid_: Stage 2, backfill, full history, "deleted" or "gone" (they are still on the computer)

**Data check**:
The page Second Look saves instead of a report when the review period has no session: what it checked for each app, the sample report and how to add sessions. It says no session was found, never that the person wasn't active.
_Avoid_: Calling it a report, "no activity", "you didn't use AI"

## Skills

**Copies that differ**:
Two folders for the same skill whose contents are different. Copies with the same contents, and one folder linked into several apps, are one skill and no finding.
_Avoid_: Duplicate (for copies with the same contents), separate copies (without saying whether they differ)

**Skills that need a fix, skills to review**:
Counts of skills, never of rows. A skill that needs a fix has a row in "Skills to fix" and is confirmed wrong or broken. An installed skill there that is only behind its source has an update: the summary and the Overview count it apart ("Two need a fix, and 26 installed skills have updates."), never among the ones that need a fix. A skill to review appears only in "Worth a look". With the up-to-date and unchecked skills they add up to the number checked, and the page, the Overview and the log give the same numbers.
_Avoid_: Counting rows as skills, a different count in the log, "need a fix" for skills that only have updates

**One fix**:
Each problem appears once in a report, with one fix. When a recommendation holds the fix for a skill, the skill's row links to that recommendation and carries no prompt of its own.
_Avoid_: The same problem as a recommendation, a "Skills to fix" row and a "Worth a look" row; two prompts that change the same skill in different ways

**Leftover folder**:
A skill folder with no SKILL.md, which no app loads. When another copy or a plugin of the same skill works, nothing is broken: it's cleanup for "Worth a look". It goes in "Skills to fix" only when no working copy reaches the app where the skill is used.
_Avoid_: Broken skill (when a working copy runs), missing skill

## The reader

Reports say "you". The profile and the report use no gendered pronouns unless the person stated their own.
_Avoid_: She, he, her, his, inferred from a name or a topic

## Events and patterns

**Correction**:
A request that opens by rejecting or redirecting the previous reply, in words the person typed. Text they pasted doesn't count.
_Avoid_: Pushback, redo

**Recurring correction**:
The same fix made by hand 3 or more times across at least 2 sessions: a project fact the AI gets wrong, copy put back in the person's own words, a number sent back for another round, a short request read the wrong way, or the same bug reported again after each fix. A candidate for a project rule, a question the AI asks before it starts, or a check that runs on its own.
_Avoid_: Pushback, nitpick, complaint

**Principles file**:
A short file in a project, such as `docs/DESIGN.md`, that holds what the person wants in product, design or security choices, drafted from their own corrections. The project's instruction file says when to read it. Recommended when at least 3 different corrections in one project, across at least 2 sessions, share one idea.
_Avoid_: Guidelines, style guide

**Restart**:
Starting the same topic over in a new session within 2 days. A restart is an event and is not counted as redoing work.
_Avoid_: Retry, abandoned session

**Repeat request**:
An opening request that matches 3 or more earlier ones and was still typed by hand: no skill ran and no schedule started it. A candidate for a skill, a hook or a suggested routine.
_Avoid_: Duplicate, restart

**Suggested routine**:
Work the person keeps starting by hand that a scheduled task could start for them: asked for on 3 or more different days in the last 60 days, or once in words that name a repeating period. A routine is a scheduled task in Claude Code or Codex. A review shows up to three as examples on one recommendation card. The app looks for more from there, and the person decides which become routines before it creates any.
_Avoid_: Automation, cron job, bot, one card per routine

**Goal worth retrying**:
A measurable result that 3 or more sessions across at least 2 weeks worked toward in one project, with different requests each time. A review proposes a retry only after a newer model comes out in an app the person used for it.
_Avoid_: Retry, repeat request

**Project retro**:
A look back at one whole project that the person runs with the AI, in the app where the project lived: the AI shows evidence from the project's history, asks one question at a time, and ends with changes the person approves. A review suggests one only for a project with at least 10 sessions over 14 days or more in the last 90 days.
_Avoid_: Postmortem, deep dive, rework (say redone work)

**Unattended run**:
A session that a scheduled task, a loop or a headless run (`claude -p`, `codex exec`) started, with nobody typing the first message.
_Avoid_: Background session, bot run

**Habit**:
A pattern that recurs across review periods. Only habits get paired with a recommendation to try.
_Avoid_: Incident, behavior

**Since your last report**:
The one before-and-after in the report: the sessions after the last report was made, beside all the earlier sessions the report covers. Habits shows it per habit as two numbers, "Since Nov 16" and "Before", with the sessions on each side. It needs 7 days since the last report and 10 sessions on each side; a first review, a report made sooner, and a side with fewer sessions show the overview alone.
_Avoid_: Last 4 weeks vs the 4 weeks before, "was" and "now" on a chart, Change (as a column), trend up or down, cycle

**Overall**:
The second part of a Habits summary: how the habit stands over the dates in view ("Overall, last 12 months"). It describes and doesn't compare.
_Avoid_: Lately, recently (for a habit's level)

**Recommendation**:
A change Second Look suggests for a habit: a saved rule, a skill, hook or schedule, a settings change, or a one-time prompt. Many habits aren't problems, so a recommendation often automates something that already works. The user can edit the prompt first. **Open in <app>** ("Open in Codex", "Open in Claude Code") opens the user's app with the recommendation's prompt typed in, including their edits; the app shows the change and waits for their yes.
_Avoid_: Fix (for a habit; "fix" stays only for skills with wrong information, as in "Skills to fix"), problem (for a habit), automation (for every recommendation), auto-fix, apply, Approve (for the open button: the yes happens in the app)

**From your last review**:
The pill on a recommendation card that the last review made and this one brings back, because the person hasn't tried it yet or should try it more (its row under "Try more" in "Following up on your last review"). It keeps its name, and its row says "See card N". Keep doing these and You can stop these get no card again.
_Avoid_: Carried over, carryover, repeat, reminder, again, still open, overdue, unfinished (on the page)

## Work categories

The six kinds of work, read from each session's opening message:

- **Coding** covers building, fixing and shipping software, including prototypes.
- **Design** covers interfaces, mockups, layouts, visuals and branding.
- **Writing** covers drafting and editing documents, decks, posts, emails and similar material.
- **Research** covers looking things up, comparing options and analyzing data.
- **Planning & ideas** covers brainstorming, plans, roadmaps and priorities.
- **Questions & advice** covers asking for advice or answers, and any session that fits none of the others.

_Avoid_: Prototyping, Writing & content, Brainstorming, Career, Consultation (the names before Nov 2026)
