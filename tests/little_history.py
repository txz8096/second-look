"""Synthetic data only: home folders for acceptance scenario S2, "little or no history: don't make things up".

    python3 tests/little_history.py HOME_DIR few|quiet|empty

  few    three Codex sessions in the last two weeks, two coding and one research, and nothing else:
         the review has evidence, but too little to describe a habit or recommend anything
  quiet  Codex and Claude Code logs that all end more than a month ago: no session in a 14-day window,
         though the apps are installed and older history exists
  empty  a home folder with no app logs at all

Dates are counted back from today, because the collector reads a window that ends now.
tests/report-little-history.mjs runs the real collector and report path on these homes.
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake

TODAY = dt.datetime.now().astimezone().replace(hour=10, minute=0, second=0, microsecond=0)

# (name, days ago, project, turns): a turn is ("u", text), ("a", text) or ("edit", path)
FEW = [
    ("few-1", 11, "budget-app", [
        ("u", "Add a currency field to the transactions table. Done when the list shows it next to each amount."),
        ("edit", "src/screens/Transactions.tsx"),
        ("a", "Added the field and showed it next to each amount."),
    ]),
    ("few-2", 8, "budget-app", [
        ("u", "Fix the date picker so it opens on today's date instead of the first of the month."),
        ("edit", "src/components/DatePicker.tsx"),
        ("a", "The picker now opens on today's date."),
    ]),
    ("few-3", 4, "notes", [
        ("u", "Research how other budgeting apps explain bank connection errors. List three examples with links."),
        ("a", "Here are three examples with links."),
    ]),
]


def codex(home, name, days, project, turns):
    start = TODAY - dt.timedelta(days=days)
    folder = Path(home) / ".codex/sessions" / start.strftime("%Y/%m/%d")
    cwd = str(Path(home) / "work" / project)
    rows = [{"timestamp": start.isoformat(), "type": "session_meta",
             "payload": {"cwd": cwd, "originator": "Codex Desktop", "source": "vscode"}}]
    for k, (kind, value) in enumerate(turns):
        at = (start + dt.timedelta(minutes=2 * k)).isoformat()
        if kind == "u":
            rows.append({"timestamp": at, "type": "response_item",
                         "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": value}]}})
            rows.append({"timestamp": at, "type": "event_msg", "payload": {"type": "user_message", "message": value}})
        elif kind == "a":
            rows.append({"timestamp": at, "type": "response_item",
                         "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": value}]}})
        else:
            rows.append({"timestamp": at, "type": "response_item", "payload": {
                "type": "custom_tool_call", "name": "apply_patch",
                "input": f"*** Begin Patch\n*** Update File: {value}\n@@\n-a\n+b\n*** End Patch"}})
    end = start + dt.timedelta(minutes=2 * len(turns))
    fake.jsonl(folder / f"{name}.jsonl", rows, end)


def build(home, case):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    if case == "few":
        for name, days, project, turns in FEW:
            codex(home, name, days, project, turns)
    elif case == "quiet":
        for name, days, project, turns in FEW:
            codex(home, name.replace("few", "old"), days + 40, project, turns)
        old = TODAY - dt.timedelta(days=45)
        fake.claude_code_log(home, "old-claude", [(old, "Summarize the beta call notes into action items with owners.")], old)
    elif case != "empty":
        raise SystemExit(f"unknown case {case!r}: use few, quiet or empty")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(sys.argv[1], sys.argv[2])
    print(json.dumps({"home": sys.argv[1], "case": sys.argv[2]}))
