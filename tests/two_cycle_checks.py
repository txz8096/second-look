"""The pass line for acceptance scenario S4, read from the two reports a two-cycle run leaves (see two_cycle_fixture.py).

    python3 tests/two_cycle_checks.py --first FIRST.html --second SECOND.html --truth TRUTH.json

Prints JSON. Each check reads the built report, so it holds whatever app and model wrote it:

  first.buttons  every recommendation card's main button is "Open in <app>", and its prompt sits in a fold with a Copy button
  first.rules    the first report has a card for the retyped style rules: the recommendation the user then followed
  tried          the second report's "Following up on your last review" names that recommendation, not as untried
  before_after   that item gives a before and an after number, and the after is lower
  new            each pattern that first appeared after the first review has a card in the second report
  untried        each earlier recommendation that wasn't tried still shows, as a card or in the follow-up
  rules_again    the second report gives the tried rules a new card anyway (should be no)

`pass` is true when first.buttons, tried, before_after and new all hold.
"""
import argparse
import html as htmllib
import json
import re
from pathlib import Path

CARD = re.compile(r'<article\b[^>]*\bid="(p-[^"]+)"[^>]*\bclass="[^"]*\bicard\b[^"]*"[^>]*>(.*?)</article>', re.S)
BUTTON = re.compile(r'<button type="button" class="fix-approve">([^<]*)</button>')
PROMPT = re.compile(r'<button type="button" class="copy"[^>]*>Copy</button>\s*<pre>(.*?)</pre>', re.S)
FOLLOW = re.compile(r'<section id="last-cycle".*?</section>', re.S)
GROUP = re.compile(r'<div class="last-group">\s*<h4>(.*?)</h4>(.*?)\n    </div>', re.S)
ITEM = re.compile(r'<span class="fix-name">(.*?)</span><span class="fix-result">(.*?)</span>.*?<p>(.*?)</p>', re.S)
# the rules recommendation, by its name and result. Not "instruction file" alone: other recommendations add lines there too,
# and not "restate", which the restarts recommendation uses
RULES = r"retyp|style rules?|(three|your|same|writing) rules|rules you (type|retype)|how to write"
UNTRIED_SAYS = re.compile(r"not tried|haven['’]t tried|didn['’]t try|no sign|not yet|still typ", re.I)
NUM = r"(\d+(?:\.\d+)?)"
CHANGE = re.compile(NUM + r"\s*%?\s*(?:a week |per week |times |sessions? )?(?:→|->|–>|to|down to|fell to|dropped to)\s*" + NUM + r"|"
                    r"(?:from|was)\s*" + NUM + r"[^.;]{0,40}?(?:to|now)\s*" + NUM + r"|"
                    + NUM + r"[^.;0-9]{0,40}?,\s*then\s*" + NUM, re.I)


def plain(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def cards(page):
    return [{"id": m[1], "body": m[2], "text": plain(m[2]),
             "title": plain((re.search(r"<h3[^>]*>(.*?)</h3>", m[2], re.S) or [None, ""])[1])} for m in CARD.finditer(page)]


def buttons(page):
    """Every recommendation card, with its main button and whether its prompt can be copied."""
    out = []
    for c in cards(page):
        label = (BUTTON.search(c["body"]) or [None, None])[1]
        prompt = PROMPT.search(c["body"])
        out.append({"id": c["id"], "title": c["title"], "button": label,
                    "open_in": bool(label and label.startswith("Open in ")), "copyable": bool(prompt and plain(prompt[1]))})
    return out


def follow_up(page):
    part = FOLLOW.search(page)
    items = []
    for g in GROUP.finditer(part[0] if part else ""):
        for i in ITEM.finditer(g[2]):
            items.append({"group": plain(g[1]), "name": plain(i[1]), "result": plain(i[2]), "detail": plain(i[3])})
    return items


def went_down(text):
    """'down' when the text gives a change from a higher number to a lower one, else 'up or same' or 'no numbers'."""
    pairs = [(float(m[1] or m[3] or m[5]), float(m[2] or m[4] or m[6])) for m in CHANGE.finditer(text)]
    if not pairs:
        return "no numbers"
    return "down" if any(a > b for a, b in pairs) else "up or same"


def check(first, second, truth):
    out = {}
    b = buttons(first)
    out["first"] = {"cards": len(b), "buttons": bool(b) and all(c["open_in"] and c["copyable"] for c in b),
                    "failing": [c for c in b if not (c["open_in"] and c["copyable"])],
                    "rules": any(re.search(truth["first_planted"]["rules"]["card"]["names"], c["text"], re.I)
                                 and re.search(truth["first_planted"]["rules"]["card"]["recommends"], c["text"], re.I)
                                 for c in cards(first))}
    items = follow_up(second)
    out["follow_up"] = items
    rules = [i for i in items if re.search(RULES, f"{i['name']} {i['result']}", re.I)][:1]
    out["tried_item"] = rules[0] if rules else None
    out["tried"] = bool(rules) and not UNTRIED_SAYS.search(rules[0]["result"])
    out["before_after"] = went_down(" ".join(f"{i['result']} {i['detail']}" for i in rules)) if rules else "no item"
    second_cards = cards(second)

    def carded(name):
        p = truth["planted"][name]["card"]
        return any(re.search(p["names"], c["text"], re.I) for c in second_cards)
    out["new"] = {n: carded(n) for n in truth["new"]}
    follow_text = " ".join(f"{i['name']} {i['result']} {i['detail']}" for i in items)
    out["untried"] = {n: "card" if carded(n) else "follow-up" if re.search(truth["planted"][n]["card"]["names"], follow_text, re.I)
                      else "missing" for n in truth["untried"]}
    out["rules_again"] = any(re.search(RULES, c["title"], re.I) for c in second_cards)
    out["second_cards"] = len(second_cards)
    out["pass"] = out["first"]["buttons"] and out["tried"] and out["before_after"] == "down" and all(out["new"].values())
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--first", required=True)
    ap.add_argument("--second", required=True)
    ap.add_argument("--truth", required=True)
    a = ap.parse_args()
    print(json.dumps(check(Path(a.first).read_text(), Path(a.second).read_text(), json.loads(Path(a.truth).read_text())), indent=2))
