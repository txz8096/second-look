"""A later review brings back last review's recommendations to try more as cards (MEL-204).

Each one is marked "From your last review", comes after every new card and before the project retro card,
and its row under "Try more" links to it with the card's number. Keep and drop rows get no card."""
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL / "scripts"))
import check_report  # noqa: E402
import fill_report  # noqa: E402
import report_content  # noqa: E402

SAMPLE = json.loads((ROOT / "tests/fixtures/sample-report.content.json").read_text())
CANDIDATES = json.loads((ROOT / "tests/fixtures/sample-candidates.json").read_text())
TEMPLATE = (SKILL / "report-template.html").read_text()
HISTORY = {"preflight": {"status": "ready", "from": "2026-11-02", "to": "2026-11-29", "all_history": True}, "session_ids": {},
           "last_complete_week": "2026-11-23", "cube": [], "scope": {"retention_days": 30, "sources": [{"id": "codex", "state": "logs"}]},
           "limits": None}
WINDOW = json.loads((ROOT / "tests/fixtures/sample-collector.json").read_text())
SCHEDULE = {"enabled": True, "every_days": 14, "method": "app", "app": "Codex", "agent": None,
            "last_review": "2026-11-29", "next_due": "2026-12-13", "unopened_report": None}


def sample():
    return copy.deepcopy(SAMPLE)


def cards(c):
    return c["recommendations"]["cards"]


def card(c, cid):
    return next(k for k in cards(c) if k["id"] == cid)


def revise(c):
    return c["overview"]["follow_up"]["revise"][0]


def problems(c):
    return report_content.validate(c, CANDIDATES)


def build(c):
    return fill_report.build(c, CANDIDATES, TEMPLATE, HISTORY, WINDOW, SCHEDULE)


class ContentTests(unittest.TestCase):
    def test_sample_carries_brief_as_card_six(self):
        self.assertEqual(problems(sample()), [])
        self.assertTrue(card(sample(), "p-brief")["from_last_review"])
        self.assertEqual([k["id"] for k in cards(sample())][-2:], ["p-brief", "p-retro"])

    def test_try_more_row_without_its_card_fails(self):
        c = sample()
        del revise(c)["card"]
        del card(c, "p-brief")["from_last_review"]
        self.assertTrue(any(p.startswith("overview.follow_up.revise[0].card: is missing") for p in problems(c)), problems(c))

    def test_keep_and_drop_rows_get_no_card(self):
        c = sample()
        row = c["overview"]["follow_up"]["revise"].pop()
        c["overview"]["follow_up"]["keep"].append(row)
        self.assertTrue(any(p.startswith("overview.follow_up.keep[2].card: is only for revise") for p in problems(c)), problems(c))

    def test_not_tried_yet_is_not_kept(self):
        c = sample()
        c["overview"]["follow_up"]["keep"][0]["result"] = "Not tried yet"
        self.assertTrue(any("goes in revise" in p for p in problems(c)), problems(c))

    def test_carried_card_comes_after_every_new_card(self):
        c = sample()
        brief = card(c, "p-brief")
        cards(c).remove(brief)
        cards(c).insert(1, brief)
        self.assertTrue(any("is a new card after p-brief" in p for p in problems(c)), problems(c))

    def test_retro_card_never_comes_back(self):
        c = sample()
        card(c, "p-retro")["from_last_review"] = True
        self.assertTrue(any("can't be set on p-retro" in p for p in problems(c)), problems(c))

    def test_first_review_carries_nothing(self):
        c = sample()
        c["review"]["first_review"] = True
        c["overview"]["follow_up"] = None
        self.assertTrue(any(p.startswith("recommendations.cards[6].from_last_review: is for a later review") for p in problems(c)), problems(c))

    def test_carried_card_needs_its_row(self):
        c = sample()
        c["overview"]["follow_up"]["revise"] = []
        self.assertTrue(any("no recommendation under overview.follow_up.revise names p-brief" in p for p in problems(c)), problems(c))

    def test_row_names_no_card_number_itself(self):
        c = sample()
        revise(c)["detail"] += " It’s recommendation 6 in this review."
        self.assertTrue(any('says "recommendation 6"' in p for p in problems(c)), problems(c))

    def test_row_names_a_card_from_the_last_review(self):
        c = sample()
        revise(c)["card"] = "p-trust"
        self.assertTrue(any("isn't a card with from_last_review set" in p for p in problems(c)), problems(c))


class FilledReportTests(unittest.TestCase):
    def test_card_has_the_pill_and_try_more_links_to_it(self):
        out = build(sample())
        head = out[out.index('<article id="p-brief"'):]
        head = head[:head.index("</div>")]
        self.assertIn('<span class="rank">7</span>', head)
        self.assertIn('<span class="pill ok carried">From your last review</span>', head)
        self.assertIn('It’s only for longer sessions on new work now. <a href="#p-brief">See card 7</a></p>', out)
        self.assertEqual(check_report.carried_problems(out), [])

    def test_new_cards_have_no_pill(self):
        out = build(sample())
        self.assertEqual(out.count("From your last review"), 1)

    def test_check_finds_a_carried_card_before_a_new_one(self):
        out = build(sample())
        trust = out.index('<article id="p-trust"')
        moved = out[:trust] + out[trust:].replace(
            '<p class="ic-tags">', '<p class="ic-tags"><span class="pill ok carried">From your last review</span> ', 1)
        found = check_report.carried_problems(moved)
        self.assertTrue(any("p-long, p-model, p-routines, p-retry come after p-trust" in p for p in found), found)
        self.assertTrue(any("p-trust is from your last review, but no row" in p for p in found), found)

    def test_check_finds_a_stale_card_number(self):
        out = build(sample()).replace("See card 7", "See card 2")
        self.assertIn('"Try more" says "See card 2" for p-brief, which is card 7', check_report.carried_problems(out))

    def test_check_finds_a_link_to_a_card_without_the_pill(self):
        out = build(sample()).replace('<span class="pill ok carried">From your last review</span> ', "")
        self.assertIn('"Try more" links to p-brief, which has no "From your last review" pill', check_report.carried_problems(out))


class CandidateTests(unittest.TestCase):
    def test_last_review_date_is_on_or_before_the_window(self):
        record = copy.deepcopy(CANDIDATES)
        cand = next(x for x in record["candidates"] if x.get("card") == "p-brief")
        cand["from_last_review"] = "2026-12-01"
        out = build(sample())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "candidates.json"
            path.write_text(json.dumps(record))
            found = check_report.candidate_problems(out, str(path))
            self.assertTrue(any('has from_last_review "2026-12-01"' in p for p in found), found)
            cand["from_last_review"] = "2026-11-15"
            path.write_text(json.dumps(record))
            found = check_report.candidate_problems(out, str(path))
            self.assertFalse(any("from_last_review" in p for p in found), found)


if __name__ == "__main__":
    unittest.main()
