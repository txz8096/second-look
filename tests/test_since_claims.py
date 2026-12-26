"""A card says a habit differs since the last report only when the collector compared it (check_report.since_problems).

SKILL.md, "One comparison: since the last report": with fewer than 7 days since the last report, fewer than 10
sessions on a side, or on a first review, the Habits page shows no comparison, so a card that states one stands alone."""
import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts"
sys.path.insert(0, str(SCRIPTS))

import check_report as check  # noqa: E402

TEMPLATE = (SCRIPTS.parent / "report-template.html").read_text(encoding="utf-8")
CLAIM = "Since your last report on Nov 16, you asked for a check in 29% of build and research sessions, down from 37% before."
ROW = {"since": 0.29, "before": 0.37, "sessions_since": 66, "sessions_before": 1251, "can_compare": True, "direction": "down"}
OK = {"status": "ok", "from": "2026-11-16", "metrics": {"checked": ROW, "restarts": dict(ROW)}}
TOO_SOON = {"status": "too_soon", "from": "2026-11-27", "to": "2026-11-29", "days_since": 2}


def report(since, evidence=CLAIM, summary="Some work goes out without a last check.", extra=""):
    return ('<main><article id="p-trust" class="icard"><div class="ic-head"><h3>New work often goes out without a last check</h3></div>'
            f'<p class="ic-summary">{summary}</p><div class="ic-ev">{evidence}</div>{extra}</article></main>'
            f"<script>\n  const SINCE = {json.dumps(since)};\n</script>")


class SinceClaimTests(unittest.TestCase):
    def test_a_claim_is_rejected_when_the_last_report_is_too_recent(self):
        problems = check.since_problems(report(TOO_SOON))
        self.assertEqual(len(problems), 1)
        self.assertIn("p-trust", problems[0])
        self.assertIn("fewer than 7 days", problems[0])

    def test_the_same_card_passes_when_the_collector_compared(self):
        self.assertEqual(check.since_problems(report(OK)), [])

    def test_every_status_without_numbers_rejects_it(self):
        for status in ("first_review", "few_since", "few_before", "unavailable"):
            self.assertEqual(len(check.since_problems(report({"status": status}))), 1, status)

    def test_a_page_without_the_block_has_nothing_to_compare_from(self):
        page = report(OK).replace("const SINCE", "const OTHER")
        self.assertEqual(len(check.since_problems(page)), 1)

    def test_a_change_in_the_summary_or_title_counts(self):
        for text in ("Restarts fell since your last report.", "Since Nov 16 you restarted more often than before.",
                     "You asked for a check in 29% of sessions, down from 37%."):
            self.assertEqual(len(check.since_problems(report(TOO_SOON, evidence="3 sessions, Nov 16–24.", summary=text))), 1, text)

    def test_a_habit_the_collector_couldnt_compare_is_rejected(self):
        thin = {**OK, "metrics": {**OK["metrics"], "checked": {**ROW, "sessions_since": 4, "can_compare": False, "direction": None}}}
        problems = check.since_problems(report(thin))
        self.assertEqual(len(problems), 1)
        self.assertIn("checked", problems[0])
        other = "Since your last report on Nov 16, 11% of sessions were restarts, up from 9% before."
        self.assertEqual(check.since_problems(report(thin, evidence=other)), [])

    def test_a_count_placed_in_time_is_no_comparison(self):
        for text in ("12 sessions restarted since your last review (Nov 16–29).",
                     "Since your last review, 5 sessions started before you gave the goal.",
                     "From your last review on Nov 15: 9 of your 14 restarts in the 4 weeks before it were sessions on new work.",
                     "In the last 4 weeks, 3 of 10 sessions began with a brief."):
            self.assertEqual(check.since_problems(report(TOO_SOON, evidence=text)), [], text)

    def test_the_prompt_and_quoted_words_arent_the_card_speaking(self):
        extra = f"<pre>{CLAIM}</pre><blockquote>{CLAIM}</blockquote>"
        self.assertEqual(check.since_problems(report(TOO_SOON, evidence="3 sessions, Nov 16–24.", extra=extra)), [])

    def test_the_sample_report_passes(self):
        self.assertEqual(check.since_problems(TEMPLATE), [])
        self.assertIn(CLAIM, TEMPLATE)


if __name__ == "__main__":
    unittest.main()
