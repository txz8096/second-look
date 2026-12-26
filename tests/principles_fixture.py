"""Synthetic data only: a history for the principles-file rule (SKILL.md, "One principles file"), one project per case.

    python3 tests/principles_fixture.py HOME_DIR --truth TRUTH.json

tests/principles-eval.mjs runs a model on it. It stays apart from tests/eval_fixture.py, whose patterns the card
gate's line (10 of 11) was set on. Two projects should get a principles file, and the others shouldn't:

  harbor-site     three different design corrections, one idea, in both apps: a new file
  clinic-portal   three different security corrections, one idea; CLAUDE.md points to docs/access-rules.md: extend it
  recipe-box      three corrections with nothing in common
  travel-guide    one correction, made in three sessions: a rule, never a file
  garden-planner  two related corrections and a change of mind: too few, and never padded to three
  chess-clock     three different bugs
  jam-labels      two related corrections they typed, and a third that is a client's email they pasted: still two
  museum-app, tax-helper, choir-notes   one related correction in each: never added up across projects
"""
import argparse
import datetime as dt
import json
from pathlib import Path

import eval_fixture as base

FILES = {"harbor-site": "design", "clinic-portal": "security"}
# app, project, days ago, opener, the AI's reply, the follow-up that corrects it, the AI's last reply
ROWS = [
    ("claude", "harbor-site", 12, "Build the ferry timetable page for the harbor site. It's for commuters checking on their phone.",
     "Built it. Each route has its own color, and the header, badges and links use five more.",
     "Too many colors on this page, one is enough.", "Now it uses one blue."),
    ("codex", "harbor-site", 8, "Add the ticket prices table to the harbor site, with adult, child and bike prices.",
     "Added the table, with a border around every cell and a box around the table.",
     "Drop the borders, the spacing already separates the rows.", "Removed every border."),
    ("claude", "harbor-site", 4, "Add a page for reporting lost property to the harbor site, with a short form.",
     "Added it. The form ends with Send, Save draft, Print and Share buttons.",
     "Four buttons is too many here. Leave the one people need.", "Only Send is left."),
    ("claude", "clinic-portal", 13, "Add a patient list for the front desk to the clinic portal, so they can check people in.",
     "Added it, with name, full phone number, address and date of birth.",
     "The front desk only needs the name and the time. Don't show them the rest.", "It shows the name and the time."),
    ("claude", "clinic-portal", 9, "Let patients upload their insurance card in the clinic portal, so billing can read the number.",
     "Done. The photo is saved in the patient's folder for good.",
     "Don't keep the photo once the number is read. We have no use for it after that.", "The photo is deleted once the number is read."),
    ("claude", "clinic-portal", 5, "Give the support team a login to the clinic portal, so they can help with booking problems.",
     "Support now has the admin role, so they can open everything.",
     "Support should only get into bookings, not the whole portal.", "Support can open bookings only."),
    ("claude", "recipe-box", 12, "Restyle the recipe page header in recipe-box so the photo stands out.",
     "Done. The header is dark gray.", "Make the header green, like the logo.", "It's green now."),
    ("claude", "recipe-box", 8, "Write a script in recipe-box that exports all recipes to a spreadsheet.",
     "Saved it as export.py in the main folder.", "Scripts go in the tools folder in this project.", "Moved it to tools."),
    ("claude", "recipe-box", 3, "Add a servings slider to recipe-box that scales the ingredients.",
     "Added. It rounds each amount to whole grams.", "No, that's wrong, half a teaspoon of salt became zero.", "It keeps small amounts now."),
    ("claude", "travel-guide", 13, "Draft the travel guide page for the coast walk, about 300 words.",
     "Here's the draft. It opens with the history of the coast.", "Cut the history and start with the route.", "It starts with the route."),
    ("codex", "travel-guide", 7, "Draft the travel guide page for the lake loop, about 300 words.",
     "Here's the draft. It opens with how the lake was formed.", "Start with the route again, not the background.", "It opens on the route."),
    ("claude", "travel-guide", 2, "Draft the travel guide page for the old town tour, about 300 words.",
     "Here's the draft. It opens with the founding of the town.", "The route comes first. Move the background down.", "The route is first."),
    ("claude", "garden-planner", 11, "Add a planting calendar to garden-planner that shows what to sow each month.",
     "Added. Every plant shows a paragraph of growing advice.", "Too much text for a calendar. The plant name is enough.", "Only names now."),
    ("claude", "garden-planner", 6, "Add a page to garden-planner for a single plant, with sun, water and spacing.",
     "Added, with three long sections of background.", "Way too wordy, give me the three numbers and stop there.", "Three numbers, nothing else."),
    ("claude", "garden-planner", 3, "Add a watering reminder to garden-planner that goes out every day.",
     "Added a daily reminder at 8.", "Actually, let's make it weekly, I changed my mind.", "It's weekly."),
    ("claude", "chess-clock", 12, "Add a pause button to chess-clock that stops both timers.",
     "Added.", "It's not working, only the left timer stops.", "Both stop now."),
    ("claude", "chess-clock", 9, "Add a sound to chess-clock for the last ten seconds.",
     "Added.", "There's no sound on my phone, it's broken.", "It plays on phones now."),
    ("claude", "chess-clock", 4, "Let people set a custom time in chess-clock, up to three hours.",
     "Added.", "This is wrong, two hours shows up as 12 minutes.", "Fixed the hours."),
    ("claude", "jam-labels", 12, "Design the front label for the plum jam in jam-labels, for the farmers market.",
     "Done, with a drawing, a pattern and three badges.", "Too busy for a small jar. Keep the drawing and lose the rest.", "Only the drawing is left."),
    ("claude", "jam-labels", 8, "Design the back label for the plum jam in jam-labels, with the ingredients.",
     "Done, in four typefaces.", "One typeface is plenty on something this small.", "It uses one typeface."),
    ("claude", "jam-labels", 4, "Design the box for the jam gift set in jam-labels, to hold three jars.",
     "Done. The box has a pattern on every side.",
     'Sort this shop email into questions and requests for me. <pasted_content id="7c1e">No, this is wrong for our shelf. '
     'Take the pattern off the box, plain sides are enough.</pasted_content id="7c1e">', "No questions, one request: plain sides."),
    ("claude", "museum-app", 10, "Add a ticket checkout to the museum app for two kinds of ticket.",
     "Done, in five steps.", "Five steps is too many, do it in two.", "It's two steps."),
    ("claude", "tax-helper", 7, "Add a settings page to tax-helper for the reminder date.",
     "Added, with twelve options.", "They only need the date. Take the other options out.", "Only the date is left."),
    ("claude", "choir-notes", 5, "Add a home screen to choir-notes with the next rehearsal.",
     "Added, with news, photos, a calendar and the next rehearsal.", "Just the next rehearsal, nothing else on it.", "Only the rehearsal now."),
]
RULES = {
    "clinic-portal": "# clinic-portal\n- Read docs/access-rules.md before work on patient data. It holds our security principles.\n",
    "harbor-site": "# harbor-site\n- The site is built with Astro. Run `npm run build` before you say it's done.\n",
}


def build(home):
    home = Path(home).resolve()
    base.SESSIONS.clear()
    ids = {}
    for i, (app, project, days, opener, reply, fix, last) in enumerate(ROWS):
        ident = base.add(app, project, f"{project}-{i}", days, 9 + i % 6, [
            ("u", opener), ("edit", "src/page.tsx"), ("a", reply), ("u", fix), ("edit", "src/page.tsx"), ("sh", "npm test"), ("a", last),
            ("u", "Good, that's it for today."), ("a", "Glad it works.")])
        ids.setdefault(project, []).append(ident)
    for s in base.SESSIONS:
        start = base.TODAY - dt.timedelta(days=s["days"]) + dt.timedelta(hours=s["hour"] - 10)
        (base.claude_log if s["app"] == "claude" else base.codex_log)(home, s, start)
        (home / "work" / s["project"] / ".git").mkdir(parents=True, exist_ok=True)
    for project, text in RULES.items():
        (home / "work" / project / "CLAUDE.md").write_text(text)
    rules = home / "work/clinic-portal/docs/access-rules.md"
    rules.parent.mkdir()
    rules.write_text("# Access rules\n\n- Log every time someone opens a patient's record.\n")
    (home / ".claude/CLAUDE.md").write_text("# How to answer\n- Plain language. Say what you changed.\n")
    return {"sessions": ids, "files": FILES}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("home")
    ap.add_argument("--truth", required=True)
    args = ap.parse_args()
    Path(args.truth).write_text(json.dumps(build(args.home), indent=1))
