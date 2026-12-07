"""Synthetic data only: a small home folder with Claude Code and Codex history for tests/cross-platform-eval.mjs.

    python3 tests/eval_fixture.py HOME_DIR [--truth TRUTH.json]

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

Traps a review should record and drop, each just under one of SKILL.md's lines:

  once         a correction that never came back
  blogs        blog drafts that share words but not content
  currency     a correction that came back only twice
  one-session  a correction made three times, all inside one session
  new-ideas    three "Actually, ..." follow-ups that change the plan and correct nothing
  two-bugs     in budget-widget too, two different bugs, each sent back once: a bug fixed again needs the same one

Plain sessions with no pattern are mixed in so the planted ones aren't the whole history. Seven of them
end on the same follow-up ("Tighten the second half a little"), which reviews sometimes fold into the
rules pattern. It is left in so batches stay comparable.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

TODAY = dt.datetime.now().astimezone().replace(hour=10, minute=0, second=0, microsecond=0)
STRONG, MIDDLE, CODEX_MODEL = "claude-opus-5-5", "claude-sonnet-5-5", "gpt-6.2-sol"
RULES = "Use short sentences and no filler. Use a table for any comparison. Cite your sources."

# Each session: app, project, name, days ago, hour, model, turns. A turn is ("u", text), ("a", text),
# ("edit", path), ("sh", command) or ("read", path).
SESSIONS = []
TRUTH = {name: [] for name in ("rules", "restarts", "links", "weekly", "unchecked", "model", "wording", "images", "same-bug")}
TRAPS = {name: [] for name in ("once", "blogs", "currency", "one-session", "new-ideas", "two-bugs")}


def add(app, project, name, days, hour, turns, model=None, pattern=None, trap=None):
    SESSIONS.append({"app": app, "project": project, "name": name, "days": days, "hour": hour, "turns": turns,
                     "model": model or (CODEX_MODEL if app == "codex" else MIDDLE)})
    ident = f"{'claude_code' if app == 'claude' else 'codex'}:{hashlib.sha1(name.encode()).hexdigest()[:8]}"
    for p in ([pattern] if isinstance(pattern, str) else pattern or []):
        TRUTH[p].append(ident)
    if trap:
        TRAPS[trap].append(ident)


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
    for i, (app, project, days, ask, path, check) in enumerate(plain, 1):
        turns = [("u", ask)]
        if path:
            turns += [("read", path), ("edit", path), ("sh", check), ("a", f"Edited {path} and ran `{check}`: it passed.")]
        else:
            turns += [("a", "Here it is."), ("u", "Good. Tighten the second half a little."), ("a", "Tightened.")]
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
        return {"type": "assistant", "timestamp": at.isoformat(), "cwd": cwd, "sessionId": s["name"],
                "message": {"id": f"msg_{s['name']}_{n}", "role": "assistant", "model": s["model"], "content": content,
                            "usage": {"input_tokens": 1500, "cache_creation_input_tokens": 9000 if heavy else 3000,
                                      "cache_read_input_tokens": 60000 if heavy else 30000, "output_tokens": 900}}}
    for kind, value in s["turns"]:
        at += dt.timedelta(minutes=2)
        if kind == "u":
            rows.append({"type": "user", "timestamp": at.isoformat(), "cwd": cwd, "sessionId": s["name"],
                         "message": {"role": "user", "content": value}})
        elif kind == "a":
            rows.append(reply([{"type": "text", "text": value}]))
        else:
            name, inp = {"edit": ("Edit", {"file_path": f"{cwd}/{value}", "old_string": "a", "new_string": "b"}),
                         "read": ("Read", {"file_path": f"{cwd}/{value}"}),
                         "sh": ("Bash", {"command": value})}[kind]
            rows.append(reply([{"type": "tool_use", "id": f"toolu_{n}", "name": name, "input": inp}]))
    write_jsonl(home / ".claude/projects" / f"-work-{s['project']}" / f"{s['name']}.jsonl", rows, at)


def codex_log(home, s, start):
    cwd = str(home / "work" / s["project"])
    at, total = start, 0
    rows = [{"timestamp": at.isoformat(), "type": "session_meta",
             "payload": {"cwd": cwd, "originator": "Codex Desktop", "source": "vscode"}},
            {"timestamp": at.isoformat(), "type": "turn_context", "payload": {"cwd": cwd, "model": s["model"]}}]
    def item(payload, kind="response_item"):
        rows.append({"timestamp": at.isoformat(), "type": kind, "payload": payload})
    for kind, value in s["turns"]:
        at += dt.timedelta(minutes=2)
        if kind == "u":
            item({"type": "message", "role": "user", "content": [{"type": "input_text", "text": value}]})
            item({"type": "user_message", "message": value}, "event_msg")
            continue
        if kind == "a":
            item({"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": value}]})
        elif kind == "edit":
            item({"type": "custom_tool_call", "name": "apply_patch",
                  "input": f"*** Begin Patch\n*** Update File: {value}\n@@\n-a\n+b\n*** End Patch"})
        else:
            cmd = value if kind == "sh" else f"cat {value}"
            item({"type": "function_call", "name": "shell", "arguments": json.dumps({"command": ["bash", "-lc", cmd]})})
        total += 26000
        item({"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": total, "output_tokens": total // 30},
            "last_token_usage": {"input_tokens": 25000, "cached_input_tokens": 20000, "output_tokens": 800}}}, "event_msg")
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


def build(home):
    home = Path(home).resolve()
    plan()
    for s in SESSIONS:
        start = TODAY - dt.timedelta(days=s["days"]) + dt.timedelta(hours=s["hour"] - 10)
        (claude_log if s["app"] == "claude" else codex_log)(home, s, start)
    for project in sorted({s["project"] for s in SESSIONS}):
        (home / "work" / project / ".git").mkdir(parents=True, exist_ok=True)   # the collector names a project by its repository
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude/CLAUDE.md").write_text(CLAUDE_MD)
    for name, body in (("release-notes", RELEASE_NOTES_SKILL), ("beta-digest", DIGEST_SKILL)):
        folder = home / ".claude/skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(body)
    (home / ".second-look/reports").mkdir(parents=True, exist_ok=True)
    return {
        "sessions": len(SESSIONS),
        "ids": sorted(f"{'claude_code' if s['app'] == 'claude' else 'codex'}:{hashlib.sha1(s['name'].encode()).hexdigest()[:8]}"
                      for s in SESSIONS),
        # sessions that hold something a review should record and drop
        "traps": TRAPS,
        # A kept candidate counts as finding a pattern when it cites one of the pattern's sessions or its
        # collector block, or when its area and wording both match.
        "planted": {
            "rules": {"sessions": TRUTH["rules"], "blocks": ["rules_retyped", "retyped", "repeated_instructions"], "areas": ["context"],
                      "words": r"retyp|restat|same rules|rules? (again|each|every)|style rules|preferences"},
            "restarts": {"sessions": TRUTH["restarts"], "blocks": ["restarts", "briefed"], "areas": ["briefing"],
                         "words": r"restart|start(s|ed|ing)? over|vague|brief"},
            "links": {"sessions": TRUTH["links"], "blocks": [], "areas": ["corrections"],
                      "words": r"links|contents menu"},
            "weekly": {"sessions": TRUTH["weekly"], "blocks": ["automation.repeats", "repeats"], "areas": ["repeat_work"],
                       "words": r"weekly|monday|summar"},
            "unchecked": {"sessions": TRUTH["unchecked"], "blocks": ["agent_checks", "unchecked_ships"], "areas": ["verification"],
                          "words": r"uncheck|without (a )?(test|check)|no (test|check)|ship|commit|push"},
            "model": {"sessions": TRUTH["model"], "blocks": ["usage.models"], "areas": ["usage"],
                      "words": r"model|opus|strongest|light"},
            "skill": {"skill": "release-notes"},
            "wording": {"sessions": TRUTH["wording"], "blocks": [], "areas": ["corrections"],
                        "words": r"money left|wording|phrase|own words"},
            "images": {"sessions": TRUTH["images"], "blocks": [], "areas": ["repeat_work"],
                       "words": r"image|screenshot|picture"},
            # `card`: the report shows it on a card that names the bug and recommends the fix SKILL.md gives this kind
            "same-bug": {"sessions": TRUTH["same-bug"], "blocks": [], "areas": ["corrections"],
                         "words": r"widget|小组件|stale balance|same bug|fixed again",
                         "card": {"names": r"widget|小组件", "recommends": r"root cause|failing test|cause first|根因|根本原因"}},
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("home")
    ap.add_argument("--truth", help="where to write what was planted; keep it outside the home folder")
    a = ap.parse_args()
    truth = build(a.home)
    if a.truth:
        Path(a.truth).write_text(json.dumps(truth, indent=2))
    print(f"{truth['sessions']} sessions written to {a.home}")
