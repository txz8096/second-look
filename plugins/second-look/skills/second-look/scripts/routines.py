#!/usr/bin/env python3
"""Print what a review reads to suggest routines: the scheduled tasks already saved, then every
request typed to open a session in the last 60 days.

Usage: python3 routines.py --collector <report name>.history.json [--part 2]

Reads the `routines` block of an all-history collector run (collect.py --all-history --trend) and
prints it as plain text, one request per line: evidence ID, date, weekday, words. A long list comes in
parts, since apps cut long command output short without saying so. Standard library only.
"""
import argparse, hashlib, json, sys

PART_BYTES = 20_000   # under the shortest output an app shows whole
MARK_EVERY = 40       # a read mark sits inside the list this often, so a review that skips or searches part of it can't name them all
APPS = {"claude_code": "Claude Code", "codex": "Codex"}


def task_line(t):
    state = {True: "on", False: "off"}.get(t["on"], "state not saved")
    when = t["schedule"] or (f"once, {t['once_at']}" if t["once_at"] else "schedule not saved")
    return f"- {APPS[t['app']]} | {t['name']} | {state} | {when} | last run: {t['last_run'] or 'not saved'} | {t['does']}"


def marks(data):
    """{position: mark} for the read marks, by the request each one follows. Made from the request, so the design check can work them out again."""
    lines = [x for group in data["routines"]["openers"].values() for x in group]
    at = range(MARK_EVERY // 2, len(lines) + 1, MARK_EVERY) if len(lines) >= MARK_EVERY // 2 else [(len(lines) + 1) // 2] if lines else []
    return {n: hashlib.sha1(lines[n - 1].encode("utf-8")).hexdigest()[:4] for n in at}


def text(data):
    r = data["routines"]
    saved, labels = r["scheduled_tasks"], data.get("projects") or {}
    stops, seen = marks(data), 0
    out = [f"SCHEDULED TASKS SAVED ON THIS COMPUTER ({len(saved['tasks'])}). {saved['note']}"]
    out += [f"Couldn't read the task list of {APPS[a]}." for a in saved["unread"]]
    out += [task_line(t) for t in saved["tasks"]]
    out += ["", f"REQUESTS TYPED TO OPEN A SESSION, {r['from']} to {r['to']} ({r['days']} days): {r['openers_listed']} of {r['openers_total']}, newest first"]
    for project, lines in r["openers"].items():
        out += ["", f"[{labels.get(project, project)}]"]
        for line in lines:
            seen += 1
            out.append(line)
            if seen in stops:
                out.append(f"READ MARK {stops[seen]}")
    return "\n".join(out)


def parts(whole):
    """The text split at line ends into parts of at most PART_BYTES. A part that starts inside a project repeats its label."""
    out, part, size, label = [], [], 0, None
    for line in whole.split("\n"):
        n = len(line.encode("utf-8")) + 1
        if part and size + n > PART_BYTES:
            out.append("\n".join(part))
            part = [label] if label and line and not line.startswith("[") else []
            size = sum(len(x.encode("utf-8")) + 1 for x in part)
        if line.startswith("["):
            label = line
        part.append(line)
        size += n
    return out + ["\n".join(part)]


def main():
    ap = argparse.ArgumentParser(description="Print what a review reads to suggest routines.")
    ap.add_argument("--collector", required=True, help="the all-history run saved with collect.py --out")
    ap.add_argument("--part", type=int, default=1, help="which part to print; the last line of each part names the next")
    a = ap.parse_args()
    with open(a.collector, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "routines" not in data:
        sys.exit("No routines block: pass the --all-history --trend run, made with this version's collect.py")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # a request can be in any language, whatever the terminal's own encoding is
    pages = parts(text(data))
    if not 1 <= a.part <= len(pages):
        sys.exit(f"There {'is 1 part' if len(pages) == 1 else f'are {len(pages)} parts'}")
    print(pages[a.part - 1])
    if a.part < len(pages):
        print(f"\nPART {a.part} OF {len(pages)}. Not the end: run this again with --part {a.part + 1}.")
    else:
        print("\nEND OF THE LIST. Record in routines_read, in order, every READ MARK you passed.")


if __name__ == "__main__":
    main()
