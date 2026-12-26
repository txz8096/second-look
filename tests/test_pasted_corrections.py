"""Synthetic data only: a correction counts in the words the user typed, never in text they pasted."""
import datetime as dt
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "plugins/second-look/skills/second-look/scripts"))
import collect

LOG = "Build log\nThe totals are wrong.\nThere is an error in step 3. 报错了"


def paste(text, tag=' id="a1b2"'):
    return f"<pasted_content{tag}>\n{text}\n</pasted_content{tag}>"


# follow-up message: does it count as a correction?
PASTED_ONLY = {
    "a pasted log": paste(LOG),
    "a request about a pasted log": "Summarize this for the team.\n" + paste(LOG),
    "a paste without an id": "Summarize this for the team.\n" + paste(LOG, ""),
    "two pastes": paste(LOG, ' id="a1"') + "\nCompare the two.\n" + paste(LOG, ' id="b2"'),
    "a paste that quotes the tag": "Summarize this.\n" + paste("</pasted_content> The totals are wrong."),
    "pushback wording in a paste": "File this feedback.\n" + paste("The copy is too polished."),
}
TYPED = {
    "typed, nothing pasted": "The totals are wrong.",
    "typed before a paste": "No, use the other file.\n" + paste("Plain notes."),
    "typed after a paste": paste("Plain notes.") + "\nNo, use the other file.",
    "typed between pastes": paste("One.", ' id="a1"') + "\nThe totals are wrong.\n" + paste("Two.", ' id="b2"'),
    "typed and pasted": "这个不对\n" + paste(LOG),
    "the tag named in passing, never closed": "Drop the <pasted_content> tag. The totals are wrong.",
}


class PastedCorrectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        self.since = self.now - dt.timedelta(days=14)

    def write(self, followup):
        """One Claude Code session: a request, a reply with its usage, then the follow-up."""
        at = [(self.now - dt.timedelta(minutes=m)).isoformat() for m in (30, 20, 10)]
        rows = [{"type": "user", "timestamp": at[0], "message": {"role": "user", "content": "Build the totals page."}},
                {"type": "assistant", "timestamp": at[1], "sessionId": "s1", "message": {
                    "id": "m1", "role": "assistant", "content": [], "usage": {"input_tokens": 10, "output_tokens": 5}}},
                {"type": "user", "timestamp": at[2], "message": {"role": "user", "content": followup}}]
        path = self.home / ".claude/projects/synthetic/s1.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def counts(self, followup):
        """The same message through each place that counts corrections."""
        self.write(followup)
        agg = collect.claude_code(str(self.home), self.since)
        [session] = collect.sessions_of([agg])
        [turn] = collect.claude_turns(str(self.home), self.since)
        return {"corrections": session["corrections"], "flagged": sum(f for _, f in session["followups"]),
                "correction_count": collect.summarize(agg, 5)["correction_count"], "redo": int(turn["redo"])}

    def test_a_match_only_in_pasted_text_does_not_count(self):
        for name, text in PASTED_ONLY.items():
            with self.subTest(name):
                self.assertEqual(self.counts(text), {"corrections": 0, "flagged": 0, "correction_count": 0, "redo": 0})

    def test_a_typed_correction_counts_with_or_without_a_paste(self):
        for name, text in TYPED.items():
            with self.subTest(name):
                self.assertEqual(self.counts(text), {"corrections": 1, "flagged": 1, "correction_count": 1, "redo": 1})

    def test_codex_replies_follow_the_same_rule(self):
        for text, redo in ((PASTED_ONLY["a request about a pasted log"], False), (TYPED["typed and pasted"], True)):
            with self.subTest(redo=redo):
                at = [(self.now - dt.timedelta(minutes=m)).isoformat() for m in (30, 20, 10)]
                usage = {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5, "total_tokens": 15}
                rows = [{"type": "event_msg", "timestamp": at[0], "payload": {"type": "user_message", "message": "Build the totals page."}},
                        {"type": "event_msg", "timestamp": at[1], "payload": {
                            "type": "token_count", "info": {"total_token_usage": usage, "last_token_usage": usage}}},
                        {"type": "event_msg", "timestamp": at[2], "payload": {"type": "user_message", "message": text}}]
                path = self.home / ".codex/sessions/2026/01/01/rollout-synthetic.jsonl"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
                self.assertEqual([t["redo"] for t in collect.codex_turns(str(self.home), self.since)], [redo])

    def test_a_next_step_with_a_paste_is_a_refinement(self):
        self.write("Also summarize this.\n" + paste(LOG))
        [session] = collect.sessions_of([collect.claude_code(str(self.home), self.since)])
        self.assertEqual((session["refinements"], session["corrections"]), (1, 0))

    def test_many_unclosed_tags_stay_quick(self):
        text = '<pasted_content id="a1"> ' * 8000   # took over 8 seconds with one pattern for the whole block
        start = time.perf_counter()
        self.assertEqual(collect.without_pastes(text), text)
        self.assertLess(time.perf_counter() - start, 1)


if __name__ == "__main__":
    unittest.main()
