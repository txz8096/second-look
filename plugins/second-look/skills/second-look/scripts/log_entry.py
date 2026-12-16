#!/usr/bin/env python3
"""Save a review's entry in log.md, one per report.

Usage: python3 log_entry.py DRAFT.md --report REPORT.html [--state-dir DIR]

fill_report.py calls save_build() when a report passes its check, so a review that stops right
there still leaves what the next one follows up on: the date, the window, the report's path and
each recommendation. That entry carries an "Unfinished:" line. The review then writes the whole
entry (SKILL.md, "Log") in a draft file, and this command puts it in the unfinished one's place.

An entry belongs to a report by its "Report:" line. A later build of the same report refreshes an
unfinished entry. It leaves a finished one as the review wrote it, and only adds a box for each
card the report gained since. The "Cards:" line, kept by this script, says which cards the entry
already covers. Standard library only, no network calls.
"""
import argparse, datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schedule  # noqa: E402

UNFINISHED = ("Unfinished: the build saved this entry and the review stopped before writing the rest. "
              "The report's content file and candidate record hold each recommendation's evidence.")
HEADING = re.compile(r"^## \d{4}-\d{2}-\d{2}\b", re.M)


def state_dir(report, given=None):
    """The Second Look folder a report's entry goes to, or None for a report saved outside one."""
    if given:
        return os.path.abspath(os.path.expanduser(given))
    folder = os.path.dirname(os.path.abspath(report))
    return os.path.dirname(folder) if os.path.basename(folder) == "reports" else None


def line(entry, name):
    m = re.search(rf"^{name}:[ \t]*(.*)$", entry, re.M)
    return m[1].strip() if m else None


def set_line(entry, name, value, after):
    """The entry with one `name: value` line, in its old place or under the `after` line."""
    new = f"{name}: {value}"
    if line(entry, name) is not None:
        return re.sub(rf"^{name}:.*$", lambda m: new, entry, count=1, flags=re.M)
    if line(entry, after) is not None:
        return re.sub(rf"^{after}:.*$", lambda m: f"{m[0]}\n{new}", entry, count=1, flags=re.M)
    head, _, rest = entry.partition("\n")
    return f"{head}\n{new}\n{rest}"


def same_report(entry, report):
    path = line(entry, "Report")
    return bool(path) and os.path.realpath(os.path.expanduser(path)) == os.path.realpath(report)


def split(text):
    """What comes before the first entry, then each entry."""
    starts = [m.start() for m in HEADING.finditer(text)]
    if not starts:
        return text, []
    return text[:starts[0]], [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


def put(log, report, make):
    """Write make(the report's entry, or None) in that entry's place, or at the end, and return it. Other entries
    stay byte for byte."""
    text = ""
    if os.path.exists(log):
        with open(log, encoding="utf-8") as f:
            text = f.read()
    head, entries = split(text)
    mine = [i for i, e in enumerate(entries) if same_report(e, report)]
    finished = [i for i in mine if line(entries[i], "Unfinished") is None]
    keep = (finished or mine or [None])[-1]
    entry = make(entries[keep].strip("\n") if keep is not None else None).strip("\n") + "\n"
    if keep is None:
        before = text or "# Second Look log\n"
        new = before + "\n" * (2 - min(2, len(before) - len(before.rstrip("\n")))) + entry
    else:
        # an entry the build saved gives way to one the review wrote for the same report
        drop = {i for i in mine if i != keep and line(entries[i], "Unfinished") is not None}
        entries[keep] = entry + ("\n" if keep < len(entries) - 1 else "")
        new = (head + "".join(e for i, e in enumerate(entries) if i not in drop)).rstrip("\n") + "\n"
    if new == text:
        return entry
    os.makedirs(os.path.dirname(log), exist_ok=True)
    target = os.path.realpath(log)
    with open(target + ".tmp", "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(target + ".tmp", target)
    return entry


def followed_up(content):
    """The report's cards the next review follows up on: all but the project retro card."""
    return [c for c in content["recommendations"].get("cards") or [] if c["id"] != "p-retro"]


def box(card):
    words = f"{card['title'].rstrip('.')}: {card['recommendation']['action'].rstrip('.')}"
    return f"[ ] {words}" + (" (from the last review)" if card.get("from_last_review") else "")


def covers(window):
    first, last = (dt.date.fromisoformat(d) for d in window)
    year = f", {first.year}" if first.year != last.year else ""
    return f"{first:%b} {first.day}{year} – {last:%b} {last.day}"


def read_everything(content, candidates, window_run, state):
    """True when the review read every app and every day since the one before it, so the next can start at its date."""
    if content["overview"].get("left_out"):
        return False
    review, run = candidates["review"], window_run or {}
    try:
        with open(os.path.join(state, "schedule.json"), encoding="utf-8") as f:
            last = json.load(f).get("last_review")
    except (OSError, ValueError):
        last = None
    since = max(last or "", schedule.stopped_review(os.path.join(state, "log.md"), before=review["date"]) or "")
    if since:
        return review["window"][0] <= since
    return bool(run.get("first_review")) or (run.get("window_days") or 0) >= 365


def build_entry(content, candidates, report, scoped):
    review, cards = candidates["review"], followed_up(content)
    run = " · ".join([review.get("app") or "unknown", review.get("model") or "unknown", f"effort {review.get('effort') or 'unknown'}"])
    return "\n".join([
        f"## {review['date']} (covers {covers(review['window'])})" + (" (scoped)" if scoped else ""),
        f"Run: {run}",
        f"Report: {report}",
        f"Cards: {' '.join(c['id'] for c in cards) or 'none'}",
        f"Recommendations: {' · '.join(box(c) for c in cards) or 'none'}",
        UNFINISHED])


def save_build(content, candidates, report, state, window_run=None):
    """The entry a passing build leaves. True when the review still has to write the rest of it."""
    report = os.path.abspath(report)

    def make(entry):
        if entry is None or line(entry, "Unfinished") is not None:
            return build_entry(content, candidates, report, scoped=not read_everything(content, candidates, window_run, state))
        logged, boxes = line(entry, "Cards"), line(entry, "Recommendations")
        if logged is None or boxes is None:   # written by hand: nothing says which cards it covers
            return entry
        added = [c for c in followed_up(content) if c["id"] not in logged.split()]
        if not added:
            return entry
        old = [] if boxes == "none" else [boxes]
        ids = [] if logged == "none" else logged.split()
        entry = set_line(entry, "Recommendations", " · ".join(old + [box(c) for c in added]), "Report")
        return set_line(entry, "Cards", " ".join(ids + [c["id"] for c in added]), "Report")
    return line(put(os.path.join(state, "log.md"), report, make), "Unfinished") is not None


def save_draft(draft, report, state):
    """The whole entry, as the review wrote it. Its Report and Cards lines come from the report."""
    report = os.path.abspath(os.path.expanduser(report))
    draft = draft.strip() + "\n"
    if len(HEADING.findall(draft)) != 1 or not HEADING.match(draft):
        raise ValueError('the draft should hold one entry, starting with its "## YYYY-MM-DD (covers …)" line')
    if line(draft, "Recommendations") is None:
        raise ValueError("the draft has no Recommendations: line, which the next review follows up on")
    draft = re.sub(r"^Unfinished:.*\n?", "", draft, flags=re.M)
    draft = set_line(draft, "Report", report, "Run")
    content = os.path.splitext(report)[0] + ".content.json"
    if os.path.exists(content):
        with open(content, encoding="utf-8") as f:
            ids = [c["id"] for c in followed_up(json.load(f))]
        draft = set_line(draft, "Cards", " ".join(ids) or "none", "Report")
    put(os.path.join(state, "log.md"), report, lambda entry: draft)


def main():
    ap = argparse.ArgumentParser(description="Save a review's whole Log entry in place of the one its build left.")
    ap.add_argument("draft", help="a file holding the entry, as SKILL.md's \"Log\" gives it")
    ap.add_argument("--report", required=True, help="the report the entry is for")
    ap.add_argument("--state-dir", help="the Second Look folder that holds log.md; by default the folder above reports/")
    a = ap.parse_args()
    state = state_dir(os.path.expanduser(a.report), a.state_dir)
    if not state:
        sys.exit("Pass --state-dir: the report isn't in a Second Look reports/ folder.")
    try:
        with open(a.draft, encoding="utf-8") as f:
            save_draft(f.read(), a.report, state)
    except (OSError, ValueError) as e:
        sys.exit(f"Couldn't save the Log entry: {e}")
    print(f"Saved the Log entry in {os.path.join(state, 'log.md')}")


if __name__ == "__main__":
    main()
