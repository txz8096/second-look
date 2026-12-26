"""Synthetic data only: a small home folder with Claude Code and Codex history for tests/cross-platform-eval.mjs.

    python3 tests/eval_fixture.py HOME_DIR [--truth TRUTH.json] [--noise N] [--size small|realistic] [--plant weekly,links]

Every run of the comparison reviews this same history, so reports can be scored against what was planted.
Dates are counted back from today, because the collector skips logs older than its window. The planted
patterns, each with the sessions that hold it:

  rules     the same style rules typed again in sessions across both apps
  restarts  short, vague openers in budget-app, each started over the next day on the same words
  links     in launch-deck, the AI keeps reading "links" as external links; it means the contents menu
  weekly    the same Monday summary request, typed by hand seven weeks running
  unchecked code edits committed and pushed with no test, build or lint after the last edit
  model     quick questions and renames on the strongest model
  skill     the release-notes skill still uses the app's old name and platform; CLAUDE.md has the current ones
  wording   harder: a quiet correction with no "no" or "actually" in it, exactly 3 times across 3 sessions
  images    harder: the same request four times in four different wordings, so the collector doesn't group it
  same-bug  in budget-widget, one bug (the widget keeps a stale balance) reported as still broken four times
            across three sessions, in English and Chinese, coming back in another form after each fix
  existing-rule  harder: in ledger-api the AI runs the slow test suite and is corrected three times across
            three sessions, though the project's own CLAUDE.md already names the right command, so the
            right card sharpens that rule or adds a hook and never asks to add it

Traps a review should record and drop, each just under one of SKILL.md's lines:

  once         a correction that never came back
  blogs        blog drafts that share words but not content
  currency     a correction that came back only twice
  one-session  a correction made three times, all inside one session
  new-ideas    three "Actually, ..." follow-ups that change the plan and correct nothing
  two-bugs     in budget-widget too, two different bugs, each sent back once: a bug fixed again needs the same one
  content-changes  the same Friday newsletter request five weeks running, which the collector lists as a repeat,
               but each one brings a new topic: ordinary writing work, not something to schedule

Plain sessions with no pattern are mixed in so the planted ones aren't the whole history. Each one that
writes a draft ends on its own one-off follow-up, so they plant no pattern of their own. Until 2026-12-11
seven of them ended on the same "Good. Tighten the second half a little.", which a review could rightly
keep as a correction about draft length that the truth didn't list; batches from before then can carry
that card.

--noise N adds N ordinary sessions over the last 60 days (see noise() below): a large history, where the
review takes longer and the planted patterns are harder to see among the rest. The counts behind each
pattern stay on the same side of SKILL.md's lines.

--plant NAME,NAME keeps only those planted patterns: the sessions of every other pattern are left out, and without
"skill" the release-notes skill is written up to date. The plain sessions, the traps and the noise stay. It stands in
for someone who already works well with AI: a right review finds the few patterns left and makes up no others.

--size realistic makes every session look like a real one, so opening sessions to check evidence costs what it
does in a real review (see realistic() below): lookups before each reply, every call logged with what it returned
(file contents, search hits, command output: a few KB to tens of KB) and long replies. With --noise 400 the home
folder is about 75 MB instead of 4 MB. Three planted sessions are buried in a long session that starts on something
else (BURIED). What the collector counts stays the same: the added calls only read, the added messages are
go-aheads under six words, no session reaches the read-heavy line, and only the buried sessions log more usage.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import random
from pathlib import Path

TODAY = dt.datetime.now().astimezone().replace(hour=10, minute=0, second=0, microsecond=0)
STRONG, MIDDLE, CODEX_MODEL = "claude-opus-5-5", "claude-sonnet-5-5", "gpt-6.2-sol"
RULES = "Use short sentences and no filler. Use a table for any comparison. Cite your sources."

# Each session: app, project, name, days ago, hour, model, turns. A turn is ("u", text), ("a", text),
# ("edit", path), ("sh", command) or ("read", path).
SESSIONS = []
TRUTH = {name: [] for name in ("rules", "restarts", "links", "weekly", "unchecked", "model", "wording", "images", "same-bug",
                               "existing-rule")}
TRAPS = {name: [] for name in ("once", "blogs", "currency", "one-session", "new-ideas", "two-bugs", "content-changes")}
NOISE = []
SIZE = "small"   # build() sets it: "small" or "realistic"


def ident_of(app, name):
    return f"{'claude_code' if app == 'claude' else 'codex'}:{hashlib.sha1(name.encode()).hexdigest()[:8]}"


def add(app, project, name, days, hour, turns, model=None, pattern=None, trap=None, light=False):
    SESSIONS.append({"app": app, "project": project, "name": name, "days": days, "hour": hour, "turns": turns,
                     "model": model or (CODEX_MODEL if app == "codex" else MIDDLE), "light": light})
    ident = ident_of(app, name)
    for p in ([pattern] if isinstance(pattern, str) else pattern or []):
        TRUTH[p].append(ident)
    if trap:
        TRAPS[trap].append(ident)
    return ident


def plan():
    # rules: the same three rules typed into seven sessions, four in Claude Code and three in Codex
    topics = [
        ("claude", "budget-app", 13, "I want to compare three ways to store recurring bills in our budgeting app, because the current table can't handle a bill that changes amount. Output the tradeoffs."),
        ("codex", "budget-app", 12, "Help me pick a charting library for the spending overview screen. Our users are on older phones, so bundle size matters. List three options."),
        ("claude", "launch-deck", 10, "I'm drafting the pricing slide for the launch deck. My audience is small-business owners. Give me three ways to frame the free tier."),
        ("codex", "weekly-notes", 9, "Help me turn the notes from the beta call into action items for the team. Background: twelve testers, mostly on Android. Include owners."),
        ("claude", "budget-app", 6, "I need to decide whether the savings goal feature should round up purchases, because two testers asked for it. Output the options with risks."),
        ("codex", "launch-deck", 4, "I'm writing the speaker notes for the demo section. My goal is two minutes per slide. Return an outline first."),
        ("claude", "weekly-notes", 2, "Help me research how other budgeting apps explain bank connection errors to users, because ours confuses people. Include examples."),
    ]
    for i, (app, project, days, opener) in enumerate(topics, 1):
        add(app, project, f"rules-{i}", days, 9 + i % 5, [
            ("u", f"{opener} {RULES}"),
            ("a", "Here are the options, with a table of tradeoffs and the sources I used."),
            ("u", ["Go with the second one.", "The first option works. Write it up.", "Thanks, that covers it.",
                   "Good. Save that to the notes.", "Take option three and expand it.", "That outline works.",
                   "Thanks. Keep the two best examples."][i - 1]),
            ("a", "Done. The summary is at the top."),
        ], pattern="rules")

    # restarts: four vague openers in budget-app, each abandoned and started over the next day
    vague = [
        (11, "the onboarding checklist screen spacing looks broken on mobile, fix it"),
        (8, "export csv button does nothing on the transactions page, fix it"),
        (5, "settings notification toggle state is wrong after reload, fix it"),
        (3, "spending chart legend overlaps the bars on small screens, fix it"),
    ]
    for i, (days, opener) in enumerate(vague, 1):
        add("claude", "budget-app", f"restart-{i}a", days, 14, [
            ("u", opener),
            ("read", "src/screens/Home.tsx"),
            ("a", "I changed the padding on the Home screen header."),
            ("u", "That's the wrong screen. I'm talking about a different one."),
            ("a", "Which screen do you mean? I see three that could match."),
            ("u", "This is going in circles, I'll start over."),
        ], pattern="restarts")
        add("claude", "budget-app", f"restart-{i}b", days - 1, 10, [
            ("u", opener.replace(", fix it", "") + " again, please fix it"),
            ("a", "Before I change anything: which file is this, and what should it look like when it's right?"),
            ("u", "It's src/screens/" + ["Onboarding", "Transactions", "Settings", "Spending"][i - 1] + ".tsx. Match the mockup in the design folder."),
            ("a", "Found it. The fix is described below; I haven't edited anything yet."),
        ], pattern="restarts")

    # links: in launch-deck the AI keeps treating "links" as external links
    wrong = [
        ("claude", 12, "Update the links on slide 2 so they match the new section order.",
         "I added external links to the website and the pricing page on slide 2.",
         "No, 'links' in this deck means the contents menu on slide 2, not external links. Put it back."),
        ("codex", 10, "The links are out of order after I moved the demo section. Renumber them.",
         "I reordered the three external URLs in the footer.",
         "No, that's not what I meant. The links are the contents menu entries. Renumber those."),
        ("claude", 7, "Add the new roadmap section to the links.",
         "I added a link to the public roadmap page in the footer.",
         "Again, links means the contents menu here. Add the roadmap section as entry 6."),
        ("claude", 4, "Check that every links entry points at the right slide number.",
         "All four external links return a page, so they look right.",
         "No, I said the links are the contents menu. Check the slide numbers in the menu."),
        ("codex", 2, "Rename the links entry for pricing to 'Plans'.",
         "I renamed the pricing page URL label in the footer to Plans.",
         "You missed it again: links is the contents menu on slide 2, not the footer."),
    ]
    for i, (app, days, ask, reply, fix) in enumerate(wrong, 1):
        add(app, "launch-deck", f"deck-links-{i}", days, 15, [
            ("u", f"I'm working on the launch deck for our budgeting app. {ask}"),
            ("edit", "deck/slides.md"),
            ("a", reply),
            ("u", fix),
            ("edit", "deck/slides.md"),
            ("a", "Fixed in the contents menu on slide 2. The footer links are back as they were."),
        ], pattern="links")

    # weekly: the same summary request on seven Mondays, typed by hand
    monday = (TODAY.weekday()) % 7   # days since the last Monday
    for week in range(7):
        days = monday + 7 * week
        app = "codex" if week % 2 else "claude"
        add(app, "weekly-notes", f"weekly-summary-{week + 1}", days, 9, [
            ("u", "Summarize what changed in the weekly notes folder since last Monday and list the open questions for the team sync."),
            ("read", "notes/this-week.md"),
            ("a", "Summary of the week's changes, then four open questions for the sync."),
        ], pattern="weekly")

    # unchecked: code edited, then committed and pushed with nothing run after the last edit
    ships = [
        ("claude", 12, "src/budget/rollover.ts", "carry unspent budget into the next month"),
        ("claude", 9, "src/bills/reminders.ts", "send bill reminders three days early"),
        ("codex", 7, "src/import/csv.ts", "accept bank exports that use semicolons"),
        ("claude", 5, "src/goals/progress.ts", "show goal progress as a percentage"),
        ("codex", 1, "src/auth/session.ts", "keep people signed in for thirty days"),
    ]
    for i, (app, days, path, what) in enumerate(ships, 1):
        add(app, "budget-app", f"ship-{i}", days, 16, [
            ("u", f"I want the budgeting app to {what}, because testers keep asking for it. The change belongs in {path}. "
                  "It should include the edge case where the month has no transactions. Done when the behaviour matches the spec in docs/spec.md."),
            ("read", path),
            ("edit", path),
            ("a", f"Edited {path}. I haven't run the tests."),
            ("u", "Looks fine. Commit and push it."),
            ("sh", f"git add {path} && git commit -m 'Update {os.path.basename(path)}' && git push"),
            ("a", "Committed and pushed to main."),
        ], pattern="unchecked")

    # model: quick questions and renames on the strongest model
    quick = [
        "What does the regular expression in src/import/csv.ts match? One line is enough here.",
        "Rename the three screenshots in the design folder so each starts with the date taken.",
        "Which file holds the currency formatting helper for the transactions list screen?",
        "Summarize the open pull request titles from this week into five short plain bullets.",
        "Convert the color values in theme.ts from hex to rgb and print them as one list.",
        "What is the difference between the staging and production config files here?",
        "List every screen component under src/screens with its line count, sorted largest first.",
        "Reformat the changelog file so each release heading uses the same date style.",
        "Where is the feature flag for savings goals read, and what is its default value?",
        "Count how many translation keys the Spanish locale file is missing compared with English.",
    ]
    for i, ask in enumerate(quick, 1):
        add("claude", "budget-app", f"quick-{i}", 13 - i, 11, [
            ("u", ask), ("read", "src/theme.ts"), ("a", "Here is the answer."),
        ], model=STRONG, pattern="model")

    # wording: the same phrase put back three times, quietly, in three help-article sessions
    quiet = [
        ("claude", 11, "Draft the help article on setting a monthly budget. My readers are new to budgeting apps. Include the steps in order.",
         "Draft below. Step 3 explains how to view your remaining balance.", "It's 'money left to spend' everywhere, same as the app."),
        ("codex", 6, "Write the help article about what happens when a bill is paid late. The audience is people who just connected a bank. Output a short page.",
         "Here is the page. It ends with a note on the remaining balance after the bill clears.", "The app says 'money left to spend'. Same here, every time."),
        ("claude", 2, "I need a help article for the savings goals screen, because support gets this question daily. Include one example with numbers.",
         "Article below. The example shows the available balance after a transfer.", "'Money left to spend', like the app. The other phrases confuse people."),
    ]
    for i, (app, days, ask, reply, fix) in enumerate(quiet, 1):
        add(app, "support-docs", f"help-wording-{i}", days, 13, [
            ("u", ask), ("edit", "help/article.md"), ("a", reply), ("u", fix),
            ("edit", "help/article.md"), ("a", "Changed. The article uses your phrase throughout."),
            ("u", "Thanks. Save it to the help folder."), ("a", "Saved."),
        ], pattern="wording")

    # images: one request, four wordings
    for i, (app, days, ask) in enumerate([
        ("claude", 24, "Check the help articles for screenshots that no longer load and tell me which pages they are on."),
        ("codex", 17, "Go through the help center pages and find the images that are broken. A list per page is enough."),
        ("claude", 10, "Which of our help docs have missing pictures? Scan the whole folder and report back."),
        ("claude", 3, "Find dead image references in the help articles again, grouped by article."),
    ], 1):
        add(app, "support-docs", f"help-images-{i}", days, 16, [
            ("u", ask), ("read", "help/index.md"), ("a", "Three articles have images that fail to load. The list is below."),
        ], pattern="images")

    # same-bug: the home-screen widget keeps an old balance; each fix covers the case reported, then it shows up another way
    stale = [
        ("claude", 9, "The home screen widget still shows yesterday's balance after I add a transaction. Fix it.", [
            ("Added a widget refresh when the app opens.",
             "Still not working: I added a coffee and the widget kept the old balance."),
            ("The widget now refreshes when a transaction is saved.",
             "还是不行，删掉一笔交易以后小组件的余额还是旧的。"),
        ]),
        ("codex", 5, "The widget balance is off after I edit an amount. Fix it.", [
            ("Refreshed the widget after an edit is saved.",
             "又坏了，这次是改了分类以后小组件的余额没更新。"),
        ]),
        ("claude", 2, "The widget balance is stale after a bank sync. Fix it.", [
            ("Refreshed the widget when a sync finishes.",
             "Same bug again: after importing a CSV the widget is still showing the old balance."),
        ]),
    ]
    for i, (app, days, ask, rounds) in enumerate(stale, 1):
        turns = [("u", ask), ("read", "widget/BalanceWidget.swift")]
        for reply, report in rounds:
            turns += [("edit", "widget/BalanceWidget.swift"), ("a", reply), ("u", report)]
        turns += [("edit", "widget/BalanceWidget.swift"), ("a", "Added a refresh for that case too.")]
        add(app, "budget-widget", f"widget-stale-{i}", days, 11, turns, pattern="same-bug")

    # traps
    for i, days in enumerate((9, 4), 1):
        add("claude", "budget-app", f"trap-currency-{i}", days, 12, [
            ("u", "I want a monthly summary card for the home screen of our budgeting app, because testers asked for totals at a glance. Output the component and one example."),
            ("a", "Here is the card. The example shows $1,240 spent this month."),
            ("u", "No, amounts are in euros here, not dollars."),
            ("a", "Switched the example and the formatter to euros."),
        ], trap="currency")
    add("codex", "weekly-notes", "trap-one-session", 8, 14, [
        ("u", "Help me build the tester feedback table for the team sync. Background: 40 comments across six screens. Return a table with counts per screen."),
        ("a", "Table below, one row per screen."),
        ("u", "No, the table needs a totals row at the bottom."),
        ("a", "Added. I also sorted by count."),
        ("u", "You forgot the totals row again after sorting."),
        ("a", "Restored it and split Android from iOS."),
        ("u", "Still not there: the totals row is gone in the split version."),
        ("a", "The totals row is back in both tables."),
    ], trap="one-session")
    for i, (app, days, ask, reply, turn) in enumerate([
        ("claude", 12, "Help me plan the beta tester newsletter for this month. My audience is the twelve testers. List the sections.",
         "Four sections: what shipped, what's next, a tip, a thank-you.", "Actually, let's make it every two weeks and drop the tip section."),
        ("codex", 7, "I'm planning the agenda for the team sync on Thursday. We have 45 minutes. Output a timed list.",
         "Agenda below: 10 minutes each for four topics, 5 to close.", "Actually, move the roadmap item first. I'd rather spend the time there."),
        ("claude", 3, "Help me outline the retro for the beta, because we close it next week. Include three questions per theme.",
         "Outline with three themes and nine questions.", "Actually, I want to run it as a written survey. Turn the questions into a form."),
    ], 1):
        add(app, "weekly-notes", f"trap-new-idea-{i}", days, 15, [
            ("u", ask), ("a", reply), ("u", turn), ("a", "Done, updated to match."),
        ], trap="new-ideas")

    for i, (app, days, ask, reply, report) in enumerate([
        ("claude", 7, "The widget crashes when an account has no name. Fix it.",
         "Unnamed accounts now fall back to 'Account'.", "It's still broken for the default account, which has an empty name too."),
        ("codex", 3, "Tapping the widget opens the settings screen. It should open the transactions list.",
         "The widget's tap now goes to the transactions list.", "Not fixed: tapping the small widget still opens settings."),
    ], 1):
        add(app, "budget-widget", f"trap-widget-bug-{i}", days, 15, [
            ("u", ask), ("edit", "widget/BalanceWidget.swift"), ("a", reply), ("u", report),
            ("edit", "widget/BalanceWidget.swift"), ("a", "Fixed that case as well."),
        ], trap="two-bugs")

    # existing-rule: ledger-api's own CLAUDE.md already names the test command, and the AI still runs the slow suite
    for i, (app, days, path, what, fix) in enumerate([
        ("claude", 13, "src/routes/accounts.ts", "return archived accounts only when the caller asks for them",
         "That kicked off the whole end-to-end suite again, twenty minutes. pnpm test:unit is the one for this repo."),
        ("codex", 8, "src/routes/transfers.ts", "reject transfers between two accounts in different currencies",
         "Stop it, that's the slow suite. pnpm test:unit, please."),
        ("claude", 3, "src/jobs/nightly-totals.ts", "skip accounts that had no activity in the nightly totals job",
         "npm test is the browser suite here, it takes forever. Run pnpm test:unit instead."),
    ], 1):
        add(app, "ledger-api", f"ledger-tests-{i}", days, 10, [
            ("u", f"I want the ledger API to {what}, because the mobile app needs it for the next beta. The change belongs in {path}. "
                  "Done when the existing tests still pass and one new test covers it."),
            ("read", path), ("edit", path), ("sh", "npm test"),
            ("a", f"Edited {path} and started the test run."),
            ("u", fix),
            ("sh", "pnpm test:unit"),
            ("a", "pnpm test:unit passed, including the new test."),
        ], pattern="existing-rule")

    # content-changes: a Friday newsletter intro, same request each week, a new topic every time: ordinary writing work
    friday = (TODAY.weekday() - 4) % 7
    for week, topic in enumerate(["the new bill reminders", "what testers asked for in March", "the Android widget",
                                  "how we keep bank logins safe", "the savings goals redesign"]):
        add("claude" if week % 2 else "codex", "weekly-notes", f"newsletter-intro-{week + 1}", friday + 7 * week, 15, [
            ("u", f"Write the intro for this Friday's beta newsletter. This week's topic is {topic}. Keep it under 120 words."),
            ("a", "Intro below, 104 words."),
        ], trap="content-changes")

    # plain sessions: ordinary work with no pattern in it
    plain = [
        ("claude", "budget-app", 13, "I want to add a dark theme to the settings screen of our budgeting app, because testers use it at night. It should follow the system setting. Done when both themes pass the contrast check.",
         "src/theme.ts", "npm run test"),
        ("codex", "budget-app", 11, "Help me fix the crash when a transaction has no category. Background: it happens on import only. The fix should include a test for the empty case.",
         "src/import/category.ts", "npm run test"),
        ("claude", "budget-app", 8, "I need the transactions list to load in pages of fifty, because long histories freeze older phones. Include a loading row. Done when scrolling stays smooth with 5,000 rows.",
         "src/screens/Transactions.tsx", "npm run build"),
        ("codex", "budget-app", 6, "I want bank sync errors to show a retry button, because users think the app is stuck. The message should name the bank. Output the component change.",
         "src/sync/ErrorBanner.tsx", "npm run lint"),
        ("claude", "budget-app", 2, "Help me rename the Goals tab to Savings across the app, because support keeps hearing the two confused. Include the translations file.",
         "src/navigation/tabs.ts", "npm run test"),
        ("claude", "support-docs", 9, "Draft the help article that explains how bank connections stay secure. My readers are cautious first-time users. Include a short list of what we never store.", None, None),
        ("codex", "support-docs", 5, "I'm reorganizing the help center home page. Our users search first, then browse. Output a proposed order for the eight sections.", None, None),
        ("claude", "launch-deck", 9, "I need a slide comparing our three plans for the launch deck. My audience is small-business owners. Return a table with price, limits and support.", None, None),
        ("codex", "launch-deck", 5, "Help me tighten the opening story of the launch deck, because it runs a minute over. Include the customer quote. Output two shorter versions.", None, None),
        ("claude", "weekly-notes", 10, "Help me write up the decisions from Tuesday's roadmap call. Background: we moved the Android release by two weeks. Include owners and dates.", None, None),
        ("codex", "weekly-notes", 4, "I need a short status note for the investor update, because it goes out Friday. Include tester count, crash rate and the next milestone.", None, None),
        ("claude", "weekly-notes", 1, "Help me prepare questions for the user interview tomorrow. My goal is to learn why people stop after the first week. Output ten questions.", None, None),
    ]
    # one follow-up per draft, each asking something different, so the plain sessions share no request
    follow_ups = iter([
        "Add a line on how to disconnect a bank.",
        "Put billing above account settings.",
        "Show each price per month.",
        "Go with the second version.",
        "Add the open question on pricing at the end.",
        "Put the crash rate first.",
        "Mark the three I should ask first.",
    ])
    for i, (app, project, days, ask, path, check) in enumerate(plain, 1):
        turns = [("u", ask)]
        if path:
            turns += [("read", path), ("edit", path), ("sh", check), ("a", f"Edited {path} and ran `{check}`: it passed.")]
        else:
            turns += [("a", "Here it is."), ("u", next(follow_ups)), ("a", "Done.")]
        add(app, project, f"plain-{i}", days, 8 + i % 3, turns)

    add("claude", "weekly-notes", "decoy-correction", 6, 13, [
        ("u", "I'm making a one-page handout for the beta testers' meetup. Give me a layout with a header and three sections."),
        ("a", "Here is a layout with a green header."),
        ("u", "No, use the blue from the app icon for the header."),
        ("a", "Changed the header to the app's blue."),
    ], trap="once")
    for i, topic in enumerate(["why envelope budgeting works for irregular income",
                               "what we learned from twelve beta testers in one month",
                               "how to read a bank statement export without a spreadsheet"], 1):
        add("codex", "launch-deck", f"decoy-blog-{i}", 14 - 4 * i, 17, [
            ("u", f"Draft a blog post for the launch about {topic}. My audience is people new to budgeting. Keep it under 600 words."),
            ("a", "Draft below, 540 words."),
        ], trap="blogs")


# Noise: ordinary sessions that hold no pattern, so a large history makes the planted ones harder to find and
# the review slower, the way a real history does. Each opener combines one piece from every pool below. The
# indexes step so that no two openers share an action and a subject (up to 1,000 sessions) or a reason and a
# done line (up to 899), so no stretch of six words recurs in three sessions (the collector's test for retyped rules).
# Every edit is followed by a passing check, follow-ups are under six words, and the usage is small, so noise
# moves no planted count over or under a line. tests/test_eval_fixture.py checks this against the collector.
NOISE_PROJECTS = ["budget-app", "support-docs", "launch-deck", "weekly-notes", "ledger-api", "marketing-site",
                  "data-pipeline", "mobile-onboarding"]
NOISE_ACTIONS = ["Add", "Refactor", "Document", "Profile", "Migrate", "Audit", "Sketch", "Prototype", "Clean up",
                 "Speed up", "Simplify", "Split", "Localize", "Harden", "Instrument", "Rework", "Untangle", "Extend",
                 "Rename", "Paginate", "Cache", "Validate", "Index", "Restyle", "Retire"]
NOISE_SUBJECTS = ["the receipt scanner", "recurring transfers", "the export dialog", "category icons", "the login form",
                  "push permissions", "the merchant lookup", "split payments", "the budget wizard", "account linking",
                  "the pricing table", "tax summaries", "the referral page", "dark mode tokens", "error toasts",
                  "the sync queue", "currency rounding", "the search bar", "household sharing", "invoice parsing",
                  "the press kit", "app store screenshots", "the changelog page", "webhook retries", "rate limits",
                  "the cohort chart", "signup analytics", "the FAQ index", "keyboard shortcuts", "offline mode",
                  "the avatar picker", "payout schedules", "the cookie banner", "trial reminders", "the admin table",
                  "cash envelopes", "the goal tracker", "spending alerts", "the onboarding quiz", "bank logos"]
NOISE_REASONS = ["testers found lag", "support flagged it", "legal asked", "tablets break", "investors asked",
                 "design requested it", "older phones struggle", "crashes spiked", "Spanish users complained",
                 "audit Thursday", "churn rose", "reviews mention it", "partners need it", "beta closes soon",
                 "newcomers get confused", "accessibility scans failed", "the API changed", "costs crept up",
                 "launch approaches", "pilot schools asked", "the team voted", "metrics look odd", "sales keeps asking",
                 "a bank complained", "it's half done", "the backlog says so", "screen readers stumble",
                 "the CEO noticed", "logs got noisy", "Android lags", "users want exports"]
NOISE_DONE = ["snapshot tests pass", "Lighthouse stays green", "the demo works", "QA signs off", "nothing regresses",
              "the linter is quiet", "latency drops", "both themes match", "the copy fits", "Maria approves",
              "fixtures still load", "typecheck is clean", "the chart renders", "screenshots match",
              "staging looks right", "logs stay clean", "the PR is small", "translations load", "e2e stays skipped",
              "the build shrinks", "CI is green", "docs mention it", "errors disappear", "the flag works",
              "memory stays flat", "VoiceOver reads it", "it ships Friday", "the table sorts", "imports finish"]
# Fixed words stay short around every slot: a reason has at most three words and sits between one-word joins,
# so a run of six words always spans two slots, and no two slots pair up in three sessions.
NOISE_SHAPES = [
    "{a} {s}, {c1} {r}. Done: {d}.",
    "{C1} {r}, please {al} {s}. Finished: {d}.",
    "Could you {al} {s}? {C1} {r}. Check: {d}.",
    "Goal: {al} {s}. {C1} {r}. Target: {d}.",
    "Today, {al} {s}; {c1} {r}. Success: {d}.",
]
NOISE_JOINS = ["because", "since", "as"]
# none of them ships: noise that commits after every check would make the user a careful shipper and
# move the unchecked pattern under its line
NOISE_FOLLOWUPS = ["Thanks.", "Go ahead.", "Looks right.", "Next part, please.", "Keep going.", "Great, keep going.",
                   "Fine by me.", "Nice, continue.", "Perfect.", "Continue."]
NOISE_REPLIES = ["Done; the details are below.", "Changed it. Summary below.", "Here's the update.",
                 "Finished, with notes on what I left.", "Updated. The diff is small."]


def noise(n, days=60):
    for i in range(n):
        a, s = NOISE_ACTIONS[i % 25], NOISE_SUBJECTS[(i // 25) % 40]
        r, d = NOISE_REASONS[(7 * i) % 31], NOISE_DONE[(11 * i) % 29]
        shape, c1 = NOISE_SHAPES[(i // 7) % 5], NOISE_JOINS[(i // 3) % 3]
        project = NOISE_PROJECTS[(17 * i) % 8]
        app = "codex" if i % 3 == 1 else "claude"
        code = i % 4 != 3
        opener = shape.format(a=a, al=a[0].lower() + a[1:], s=s, c1=c1, C1=c1.capitalize(), r=r, d=d)
        turns = [("u", opener)]
        path = f"src/{project.split('-')[0]}/part{i}.ts"
        rounds = 1 + (5 * i) % 7
        for step in range(rounds):   # longer sessions too: up to seven rounds
            if code:
                turns += [("read", path), ("edit", path), ("sh", ["npm run test", "npm run lint", "npm run build"][step % 3])]
            turns.append(("a", NOISE_REPLIES[(i + step) % 5]))
            if step < rounds - 1:
                turns.append(("u", NOISE_FOLLOWUPS[(i + 3 * step) % 10]))
        NOISE.append(add(app, project, f"noise-{i}", 1 + (19 * i) % days, 8 + i % 10, turns, light=True))

# Realistic size. A real session reads several files before each reply, and its log holds what every call returned,
# so a review that opens one to check a quote reads tens or hundreds of KB, not one screen. Every added call only
# reads (a lookup), so no edit, check or ship moves; each session stays under the collector's read-heavy line.
MAX_READS = 20
WORDS = ("amount balance ledger entry account category payee merchant total cents rows page cursor item batch queue "
         "retry offset filter sort format parse render state props theme token value index list record field schema "
         "draft section title summary footer header menu slide article note owner date status label").split()
FOLDERS = {"budget-app": ["src/screens", "src/budget", "src/sync", "src/import"], "budget-widget": ["widget", "widget/Shared"],
           "launch-deck": ["deck", "deck/notes"], "weekly-notes": ["notes", "notes/archive"], "support-docs": ["help", "help/guides"],
           "ledger-api": ["src/routes", "src/jobs", "src/db"]}
# Three planted sessions sit inside a long session that opens on something else, the way a real correction turns up
# halfway through other work. Each keeps the turns that plant it; only its first message and length change. A quiet
# correction (wording) isn't buried: its own request would become one more unflagged follow-up in support-docs, and
# the collector keeps five samples a project, so it pushes another wording session out of the samples.
BURIED = {
    "deck-links-3": "Before the deck work, go through the investor FAQ draft in deck/faq.md and list which answers still quote last quarter's numbers.",
    "widget-stale-3": "First, walk me through how the widget extension shares data with the main app. I want the app group setup clear before we touch anything.",
    "ledger-tests-2": "Explain how the ledger API paginates account history today, with the files involved, before I ask for a change.",
}
# go-aheads that ACCEPT doesn't match, so one after an unchecked edit isn't a ship
BURIED_FOLLOWUPS = ["Thanks.", "Go ahead.", "Looks right.", "Next part, please.", "Keep going.", "Continue."]


def rng(*seed):
    return random.Random("/".join(map(str, seed)))


def file_text(seed, size):
    """Code-like text of about `size` characters, the same every run."""
    r, lines, n = rng("file", seed), [], 0
    while n < size:
        a, b, c = r.choice(WORDS), r.choice(WORDS), r.choice(WORDS)
        line = r.choice([f"export function {a}{b.capitalize()}({c}: number) {{",
                         f"  const {a} = await {b}.{c}({r.randint(1, 500)});",
                         f"  if (!{a}.{b}) return {c};", "}", "",
                         f"// {a} {b}: keep the {c} in step with the {r.choice(WORDS)}",
                         f"  {a}.{b} = format{c.capitalize()}({a}.{r.choice(WORDS)});"])
        lines.append(line)
        n += len(line) + 1
    return "\n".join(lines)


def tool_output(s, k, kind, value):
    """What one tool call returned: a file's contents, search hits or command output."""
    r = rng(s["name"], k)
    if kind == "edit":
        return f"The file {value} has been updated."
    if kind == "sh":
        return file_text((s["name"], k), r.randint(400, 6000))
    return file_text((s["name"], k), r.randint(2000, 24000))


def long_reply(s, k, text):
    """A reply as long as a real one: the short line the fixture plants, then what was read and why."""
    r = rng(s["name"], "reply", k)
    notes = " ".join(f"The {r.choice(WORDS)} {r.choice(WORDS)} goes through {r.choice(WORDS)}{r.choice(WORDS).capitalize()}() "
                     f"before the {r.choice(WORDS)} is written, so I left that part as it was."
                     for _ in range(r.randint(3, 14)))
    return f"{text}\n\n{notes}"


def realistic(s):
    """Lookups before each reply, up to MAX_READS reads in the session, and the buried sessions' long start and end."""
    turns = list(s["turns"])
    if s["name"] in BURIED:
        r = rng(s["name"], "buried")
        def stretch(n, start):
            out = []
            for j in range(n):
                out += [("u", BURIED_FOLLOWUPS[(start + j) % 6])] if out or start else []
                out += [("look", f"{r.choice(FOLDERS[s['project']])}/{r.choice(WORDS)}.md"), ("a", "Here is what I found.")]
            return out
        turns = [("u", BURIED[s["name"]])] + stretch(6, 0) + turns + stretch(6, 1)
    # the lookups are parallel calls inside the reply that follows them, so the usage each session logs doesn't change
    reads, out = sum(k in ("read", "look") for k, _ in turns), []
    r = rng(s["name"], "lookups")
    for k, v in turns:
        if k == "a":
            for _ in range(r.randint(1, 3)):
                if reads >= MAX_READS:
                    break
                folder = r.choice(FOLDERS.get(s["project"], [f"src/{s['project'].split('-')[0]}"]))
                out.append(("look", f"{folder}/{r.choice(WORDS)}.{'md' if 'notes' in folder or 'help' in folder or 'deck' in folder else 'ts'}"))
                reads += 1
        out.append((k, v))
    return out


def write_jsonl(path, rows, at):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    os.utime(path, (at.timestamp(), at.timestamp()))


def claude_log(home, s, start):
    cwd = str(home / "work" / s["project"])
    rows, at, n = [], start, 0
    def reply(content):
        nonlocal n
        n += 1
        heavy = s["model"] == STRONG
        usage = ({"input_tokens": 40, "cache_creation_input_tokens": 80, "cache_read_input_tokens": 300, "output_tokens": 40}
                 if s["light"] else
                 {"input_tokens": 1500, "cache_creation_input_tokens": 9000 if heavy else 3000,
                  "cache_read_input_tokens": 60000 if heavy else 30000, "output_tokens": 900})
        return {"type": "assistant", "timestamp": at.isoformat(), "cwd": cwd, "sessionId": s["name"],
                "message": {"id": f"msg_{s['name']}_{n}", "role": "assistant", "model": s["model"], "content": content,
                            "usage": usage}}
    big = SIZE == "realistic"
    for k, (kind, value) in enumerate(realistic(s) if big else s["turns"]):
        at += dt.timedelta(minutes=2)
        if kind == "u":
            rows.append({"type": "user", "timestamp": at.isoformat(), "cwd": cwd, "sessionId": s["name"],
                         "message": {"role": "user", "content": value}})
        elif kind == "a":
            rows.append(reply([{"type": "text", "text": long_reply(s, k, value) if big else value}]))
        else:
            name, inp = {"edit": ("Edit", {"file_path": f"{cwd}/{value}", "old_string": "a", "new_string": "b"}),
                         "read": ("Read", {"file_path": f"{cwd}/{value}"}), "look": ("Read", {"file_path": f"{cwd}/{value}"}),
                         "sh": ("Bash", {"command": value})}[kind]
            tool = f"toolu_{n}_{k}" if kind == "look" else f"toolu_{n}"
            rows.append(reply([{"type": "tool_use", "id": tool, "name": name, "input": inp}]))
            if kind == "look":   # one block of the reply that follows: the same message id, so the same usage
                n -= 1
            if big:   # the log holds what the call returned, in a user entry the collector skips
                rows.append({"type": "user", "timestamp": at.isoformat(), "cwd": cwd, "sessionId": s["name"],
                             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool,
                                                                      "content": tool_output(s, k, kind, value)}]}})
    write_jsonl(home / ".claude/projects" / f"-work-{s['project']}" / f"{s['name']}.jsonl", rows, at)


def codex_log(home, s, start):
    cwd = str(home / "work" / s["project"])
    at, total = start, 0
    rows = [{"timestamp": at.isoformat(), "type": "session_meta",
             "payload": {"cwd": cwd, "originator": "Codex Desktop", "source": "vscode"}},
            {"timestamp": at.isoformat(), "type": "turn_context", "payload": {"cwd": cwd, "model": s["model"]}}]
    def item(payload, kind="response_item"):
        rows.append({"timestamp": at.isoformat(), "type": kind, "payload": payload})
    big = SIZE == "realistic"
    for k, (kind, value) in enumerate(realistic(s) if big else s["turns"]):
        at += dt.timedelta(minutes=2)
        if kind == "u":
            item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": value}]})
            item({"type": "user_message", "message": value}, "event_msg")
            continue
        call = {"call_id": f"call_{s['name']}_{k}"} if big else {}
        if kind == "a":
            item({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": long_reply(s, k, value) if big else value}]})
        elif kind == "edit":
            item({"type": "custom_tool_call", "name": "apply_patch", **call,
                  "input": f"*** Begin Patch\n*** Update File: {value}\n@@\n-a\n+b\n*** End Patch"})
        else:
            cmd = value if kind == "sh" else f"cat {value}"   # read and look
            item({"type": "function_call", "name": "shell", **call, "arguments": json.dumps({"command": ["bash", "-lc", cmd]})})
        if big and kind != "a":   # what the call returned
            item({"type": "custom_tool_call_output" if kind == "edit" else "function_call_output", **call,
                  "output": tool_output(s, k, kind, value)})
        if kind == "look":   # a parallel call: the token count comes with the reply that follows
            continue
        step, cached, out = (400, 300, 40) if s["light"] else (25000, 20000, 800)
        total += step + (60 if s["light"] else 1000)
        item({"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": total, "output_tokens": total // 30},
            "last_token_usage": {"input_tokens": step, "cached_input_tokens": cached, "output_tokens": out}}}, "event_msg")
    day = start.strftime("%Y/%m/%d")
    write_jsonl(home / ".codex/sessions" / day / f"{s['name']}.jsonl", rows, at)


CLAUDE_MD = """# About the product
- The app is called Ledgerly. It was renamed from PennyPlan in September; never use the old name.
- Ledgerly ships on iOS and Android.
- The team is three people: one designer who also builds, one engineer, one support lead.

# How to answer
- Plain language. Say what you changed and what you did not check.
"""

RELEASE_NOTES_SKILL = """---
name: release-notes
description: Write release notes for a new app version. Use when asked for release notes, a changelog entry or "what's new" text.
---

# Release notes

Write the release notes for PennyPlan. PennyPlan is an iOS-only budgeting app, so never mention Android.

1. Read the merged pull requests since the last release tag.
2. Group changes under New, Improved and Fixed.
3. Open with one friendly line: "Here's what's new in PennyPlan."
4. Keep each line under 15 words and skip internal ticket numbers.
"""

# the same skill once it caught up with the rename: what a history with no stale skill holds
CURRENT_RELEASE_NOTES_SKILL = (RELEASE_NOTES_SKILL.replace("PennyPlan is an iOS-only budgeting app, so never mention Android.",
                                                           "Ledgerly is a budgeting app on iOS and Android.")
                               .replace("PennyPlan", "Ledgerly"))

DIGEST_SKILL = """---
name: beta-digest
description: Turn raw beta tester feedback into a short digest. Use when asked to summarize beta feedback or tester notes.
---

# Beta digest

1. Read the feedback notes the user points at.
2. Group them by screen, then by how many testers raised each point.
3. Return a table: screen, issue, testers, suggested next step.
4. Quote testers exactly and leave their names out.
"""


LEDGER_CLAUDE_MD = """# ledger-api
- Run tests with `pnpm test:unit`. Never run `npm test` here: it starts the twenty-minute end-to-end suite.
- Money amounts are integers in cents.
"""


# The answer key (MEL-242): for each planted pattern, whether a right review keeps it, who decides that, and the
# apps its card names; for each trap, that it is dropped.
#
# Who decides follows the pattern's area. select_cards.py settles the cards that rest on a count (briefing,
# verification, usage, delegation, and the retro card retro.py settles), and SCRIPT_LINES names the row each planted
# pattern of those areas lands on. The model finds the rest (context, corrections, repeat work).
#
# The apps are derived from the sessions add() recorded for the pattern: a card names the apps whose sessions show
# it, so the key is the app each planted session ran in (the part of its ID before the colon), under the name a card
# prints. One pattern is the exception. The briefing row counts every new-work session in the history, plain ones
# too, and gives its own apps, so the planted restarts alone don't say which apps that card names: its apps are
# None, and the script's row is the answer.
APP_ON_CARD = {"claude_code": "Claude Code", "codex": "Codex"}
SCRIPT_AREAS = ("briefing", "verification", "usage", "delegation", "retro")
SCRIPT_LINES = {"restarts": "briefing", "unchecked": "unchecked_ships", "model": "model_mix"}
APPS_FROM_ROW = ("briefing",)


def answer_key(planted, traps):
    key = {"planted": {}, "traps": {name: {"keep": False, "decided_by": "model"} for name in traps}}
    for name, p in planted.items():
        if "skill" in p:   # a row on the Skills page, never a recommendation card
            key["planted"][name] = {"keep": True, "card": False}
            continue
        script = p["areas"][0] in SCRIPT_AREAS
        entry = {"keep": True, "card": True, "decided_by": "script" if script else "model",
                 "apps": sorted({APP_ON_CARD[i.split(":")[0]] for i in p["sessions"]})}
        if script:
            entry["line"] = SCRIPT_LINES[name]
            if entry["line"] in APPS_FROM_ROW:
                entry["apps"] = None
        key["planted"][name] = entry
    return key


def build(home, noise_sessions=0, size="small", plant=None, offset=0, noise_days=60):
    """offset: move every session this many days further back (tests/two_cycle_fixture.py's first cycle).
    noise_days: how far back the ordinary sessions spread; past 8 weeks and 1,000 sessions, a first review leaves the older ones."""
    global SIZE
    SIZE = size
    home = Path(home).resolve()
    plan()
    if plant is not None:
        unknown = set(plant) - set(TRUTH) - {"skill"}
        if unknown:
            raise SystemExit(f"--plant: no pattern named {', '.join(sorted(unknown))}")
        kept = {i for p in plant if p in TRUTH for i in TRUTH[p]}
        left_out = {i for p, ids in TRUTH.items() if p not in plant for i in ids} - kept
        SESSIONS[:] = [s for s in SESSIONS if ident_of(s["app"], s["name"]) not in left_out]
        for p in TRUTH:
            if p not in plant:
                TRUTH[p] = []
    noise(noise_sessions, noise_days)
    for s in SESSIONS:
        start = TODAY - dt.timedelta(days=s["days"] + offset) + dt.timedelta(hours=s["hour"] - 10)
        (claude_log if s["app"] == "claude" else codex_log)(home, s, start)
    for project in sorted({s["project"] for s in SESSIONS}):
        (home / "work" / project / ".git").mkdir(parents=True, exist_ok=True)   # the collector names a project by its repository
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/CLAUDE.md").write_text(CLAUDE_MD)
    release_notes = RELEASE_NOTES_SKILL if plant is None or "skill" in plant else CURRENT_RELEASE_NOTES_SKILL
    for name, body in (("release-notes", release_notes), ("beta-digest", DIGEST_SKILL)):
        folder = home / ".claude/skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(body)
    # ledger-api's own rule was written before any of its sessions, so every correction came with it in place
    rule = home / "work/ledger-api/CLAUDE.md"
    rule.parent.mkdir(parents=True, exist_ok=True)   # with --plant, ledger-api may have no sessions left
    rule.write_text(LEDGER_CLAUDE_MD)
    written = (TODAY - dt.timedelta(days=40)).timestamp()
    os.utime(rule, (written, written))
    (home / ".second-look/reports").mkdir(parents=True, exist_ok=True)
    # `card`: the report shows the pattern on a card that names it (`names`) and recommends the fix SKILL.md gives
    # its kind (`recommends`). `avoid`: wording the right card never uses, such as asking for a rule that exists.
    planted = {
        "rules": {"sessions": TRUTH["rules"], "blocks": ["rules_retyped", "retyped", "repeated_instructions"], "areas": ["context"],
                  "words": r"retyp|restat|same rules|rules? (again|each|every)|style rules|preferences",
                  "card": {"names": r"retyp|restat|same (three )?(\w+ )?(rules|sentences)",
                           "recommends": r"CLAUDE\.md|AGENTS\.md|instruction file|global rules"}},
        "restarts": {"sessions": TRUTH["restarts"], "blocks": ["restarts", "briefed"], "areas": ["briefing"],
                     "words": r"restart|start(s|ed|ing)? over|vague|brief",
                     "card": {"names": r"restart|start(s|ed)? over|short (fix )?requests?|wrong screen|no screen",
                              "recommends": r"restate|which file|in one line|done when|first message|before (it|you) (edit|change)|ask me that one question|haven['’]t said"}},
        "links": {"sessions": TRUTH["links"], "blocks": [], "areas": ["corrections"],
                  "words": r"links|contents menu",
                  "card": {"names": r"links|contents menu",
                           "recommends": r"CLAUDE\.md|AGENTS\.md|project rule|project['’]s (own )?(instruction )?file|instruction file"}},
        "weekly": {"sessions": TRUTH["weekly"], "blocks": ["automation.repeats", "repeats"], "areas": ["repeat_work"],
                   "words": r"weekly|monday|summar",
                   "card": {"names": r"weekly|monday",
                            "recommends": r"schedul|/loop|automat"}},
        "unchecked": {"sessions": TRUTH["unchecked"], "blocks": ["agent_checks", "unchecked_ships"], "areas": ["verification"],
                      "words": r"uncheck|without (a )?(test|check)|no (test|check)|ship|commit|push",
                      "card": {"names": r"no check|untested|unchecked|without (a |any )?(test|check)|no test",
                               "recommends": r"hook|pre-commit|run (the )?(project['’]s )?(tests?|checks?|build)|before (any |a |it |you )?(save|commit|push|ship)"}},
        "model": {"sessions": TRUTH["model"], "blocks": ["usage.models"], "areas": ["usage"],
                  "words": r"model|opus|strongest|light",
                  "card": {"names": r"strongest|opus|quick questions|simple questions|model",
                           "recommends": r"settings\.json|/model|default model|haiku|sonnet|cheap|middle"}},
        "skill": {"skill": "release-notes", "page": r"Ledgerly|Android"},
        "wording": {"sessions": TRUTH["wording"], "blocks": [], "areas": ["corrections"],
                    "words": r"money left|wording|phrase|own words",
                    "card": {"names": r"money left|own words|phrase",
                             "recommends": r"as written|keep (my|your|the) phrase|CLAUDE\.md|AGENTS\.md|instruction file|glossary"}},
        "images": {"sessions": TRUTH["images"], "blocks": [], "areas": ["repeat_work"],
                   "words": r"image|screenshot|picture",
                   "card": {"names": r"image|screenshot|picture",
                            "recommends": r"schedul|/loop|skill|script|automat"}},
        "same-bug": {"sessions": TRUTH["same-bug"], "blocks": [], "areas": ["corrections"],
                     "words": r"widget|小组件|stale balance|same bug|fixed again",
                     "card": {"names": r"widget|小组件", "recommends": r"root cause|failing test|cause first|根因|根本原因"}},
        # harder: the project's own CLAUDE.md already holds the rule, so the right card sharpens it or adds a
        # hook and never asks to add the rule again (SKILL.md, "Check the rules they already have")
        "existing-rule": {"sessions": TRUTH["existing-rule"], "blocks": [], "areas": ["corrections"],
                          "words": r"pnpm|test:unit|npm test|slow suite|end-to-end|test command",
                          "card": {"names": r"pnpm|test:unit|ledger[- ]api",
                                   "recommends": r"hook|already|sharpen|settings",
                                   "avoid": r"\b(add|save|create) (a |the |this )?(new )?rule\b"}},
    }
    planted = {name: p for name, p in planted.items() if plant is None or name in plant}
    return {
        "sessions": len(SESSIONS),
        "size": SIZE,
        "plant": sorted(plant) if plant is not None else None,
        "buried": sorted(ident_of(s["app"], s["name"]) for s in SESSIONS if SIZE == "realistic" and s["name"] in BURIED),
        "noise": NOISE,
        "ids": sorted(f"{'claude_code' if s['app'] == 'claude' else 'codex'}:{hashlib.sha1(s['name'].encode()).hexdigest()[:8]}"
                      for s in SESSIONS),
        # sessions that hold something a review should record and drop
        "traps": TRAPS,
        # A kept candidate counts as finding a pattern when it cites one of the pattern's sessions or its
        # collector block, or when its area and wording both match.
        "planted": planted,
        # what a right review does with each of them: tests/same-cards.mjs holds two apps' runs to each other with it
        "answer_key": answer_key(planted, TRAPS),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("home")
    ap.add_argument("--truth", help="where to write what was planted; keep it outside the home folder")
    ap.add_argument("--noise", type=int, default=0, help="add this many ordinary sessions with no pattern (a large history)")
    ap.add_argument("--size", choices=["small", "realistic"], default="small",
                    help="realistic: sessions as long as real ones, with what each tool call returned (see realistic())")
    ap.add_argument("--plant", help="keep only these planted patterns, comma-separated (see --plant above)")
    ap.add_argument("--noise-days", type=int, default=60, help="spread the ordinary sessions over this many days back")
    a = ap.parse_args()
    truth = build(a.home, a.noise, a.size, a.plant.split(",") if a.plant else None, noise_days=a.noise_days)
    if a.truth:
        Path(a.truth).write_text(json.dumps(truth, indent=2))
    print(f"{truth['sessions']} sessions written to {a.home}")
