"""Synthetic data only: the collector reads the Codex logs that Codex compressed.

Codex compresses a session log with zstd about a week after its last write and renames it `.jsonl.zst`.
The collector once read only `.jsonl`, so a review of more than a week left most Codex sessions out and
said nothing. On the computer where this was found, 138 of the 145 Codex logs from the last 30 days were
compressed.

The same history gives the same output whether or not Codex compressed it. Where nothing on the computer
opens a compressed log, the collector counts the ones it left out.
"""
import datetime as dt
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import collect

SKILL = " ".join((SCRIPTS.parent / "SKILL.md").read_text().split())
USAGE = {"timestamp": fake.iso(fake.T), "type": "event_msg", "payload": {
    "type": "token_count", "info": {"total_token_usage": {"n": 1}, "last_token_usage": {"input_tokens": 100, "output_tokens": 10}},
    "rate_limits": {"limit_id": "codex", "primary": {"used_percent": 40, "window_minutes": 300,
                                                     "resets_at": int((fake.T + dt.timedelta(hours=5)).timestamp())}}}}


def zstd_frame(data):
    """A zstd file holding `data` in raw blocks, written by hand so the test needs no compressor."""
    out = bytes.fromhex("28b52ffd") + b"\xa0" + struct.pack("<I", len(data))
    blocks = [data[i:i + 100_000] for i in range(0, len(data), 100_000)] or [b""]
    for n, block in enumerate(blocks):
        out += struct.pack("<I", len(block) << 3 | (n == len(blocks) - 1))[:3] + block
    return out


def compress(home):
    """What Codex does to an older log: the same bytes compressed, the same modification time, `.zst` added."""
    logs = sorted(Path(home, ".codex/sessions").rglob("*.jsonl"))
    for log in logs:
        stat = log.stat()
        packed = log.with_name(log.name + ".zst")
        packed.write_bytes(zstd_frame(log.read_bytes()))
        os.utime(packed, (stat.st_atime, stat.st_mtime))
        log.unlink()
    return len(logs)


def history(home):
    fake.codex(home)
    folder = Path(home) / ".codex/sessions/2026/10/12"
    fake.codex_session(folder, "metered", [(fake.T, "Check the totals in the budget export.")], extra=[USAGE])


def run(home):
    out = Path(home) / "run.json"
    subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--home", home, "--all-history", "--out", str(out)],
                   capture_output=True, text=True, check=True)
    return json.loads(out.read_text())


def can_open_zstd():
    try:
        from compression import zstd   # noqa: F401
        return True
    except ImportError:
        return bool(shutil.which("zstd")) or any(
            os.access(p, os.X_OK) for p in ("/opt/homebrew/bin/zstd", "/usr/local/bin/zstd", "/usr/bin/zstd"))


NEEDS_ZSTD = unittest.skipUnless(can_open_zstd(), "needs Python 3.14 or a zstd command to open a compressed log")


class CompressedCodexLogTests(unittest.TestCase):
    @NEEDS_ZSTD
    def test_a_compressed_history_gives_the_same_output_as_the_same_history_uncompressed(self):
        with tempfile.TemporaryDirectory() as home:
            history(home)
            plain = run(home)
            self.assertGreater(compress(home), 0)
            packed = run(home)
        self.assertGreater(plain["sessions_read"]["by_app"]["codex"], 0)
        self.assertEqual(packed["sessions_read"], plain["sessions_read"])
        self.assertEqual(packed["session_ids"], plain["session_ids"])
        self.assertEqual(packed, plain)

    @NEEDS_ZSTD
    def test_usage_and_limit_readings_come_from_compressed_logs_too(self):
        with tempfile.TemporaryDirectory() as home:
            history(home)
            compress(home)
            self.assertEqual([t["session"] for t in collect.codex_turns(home, fake.CUTOFF)], ["metered"])
            self.assertEqual([r["session"] for r in collect.codex_limit_readings(home, fake.CUTOFF)], ["metered"])
            self.assertEqual(len(collect.session_starts(home, fake.T)["codex"]),
                             len(collect.codex(home, dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)).sessions))

    def test_a_log_in_both_forms_is_read_once(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / ".codex/sessions/2026/10/12"
            log = fake.codex_session(folder, "real", [(fake.T, fake.OPENER)])
            Path(str(log) + ".zst").write_bytes(zstd_frame(Path(log).read_bytes()))
            self.assertEqual(collect.codex_logs(home), [str(log)])

    def test_with_nothing_to_open_them_the_collector_counts_the_compressed_logs_it_left_out(self):
        with tempfile.TemporaryDirectory() as home:
            history(home)
            in_window = len([p for p in Path(home, ".codex/sessions").rglob("*.jsonl")
                             if p.stat().st_mtime >= fake.CUTOFF.timestamp()])
            compress(home)
            fake.codex_session(Path(home) / ".codex/sessions/2026/10/12", "recent", [(fake.T, fake.OPENER)])
            with mock.patch.object(collect, "zstd_reader", return_value=None):
                agg = collect.codex(home, fake.CUTOFF)
                self.assertEqual(agg.sessions, {"recent"})
                self.assertEqual(agg.compressed_unread, in_window)
                self.assertEqual(agg.read_issues, {"compressed"})
                self.assertEqual(collect.source_read_issue(agg), "partial")
                self.assertEqual([collect.log_name(p) for p in collect.codex_logs(home)], ["recent"])
                self.assertEqual(collect.codex_turns(home, fake.CUTOFF), [])

    def test_the_source_row_carries_the_count(self):
        with tempfile.TemporaryDirectory() as home:
            history(home)
            compress(home)
            with mock.patch.object(collect, "zstd_reader", return_value=None):
                agg = collect.codex(home, fake.CUTOFF)
                scope = collect.data_scope(home, [agg], {})
        row = next(s for s in scope["sources"] if s["id"] == "codex")
        self.assertEqual(row["read_issue"], "unreadable")
        self.assertEqual(row["compressed_unread"], agg.compressed_unread)
        self.assertNotIn("other_read_issue", row)

    def test_the_source_row_says_when_more_than_the_compressed_logs_is_missing(self):
        with tempfile.TemporaryDirectory() as home:
            history(home)
            compress(home)
            (Path(home) / ".codex/sessions/2026/10/12/broken.jsonl").write_text("not json\n")
            with mock.patch.object(collect, "zstd_reader", return_value=None):
                agg = collect.codex(home, fake.CUTOFF)
                scope = collect.data_scope(home, [agg], {})
        row = next(s for s in scope["sources"] if s["id"] == "codex")
        self.assertGreater(row["compressed_unread"], 0)
        self.assertIs(row["other_read_issue"], True)

    def test_skill_tells_the_model_what_to_say_and_not_to_blame_the_sandbox(self):
        part = SKILL.split("**Codex compressed older session logs.**")[1].split("**")[0]
        self.assertIn("`compressed_unread`", part)
        self.assertIn("installs nothing", part)
        self.assertIn("Don't rerun outside the sandbox for this", part)


if __name__ == "__main__":
    unittest.main()
