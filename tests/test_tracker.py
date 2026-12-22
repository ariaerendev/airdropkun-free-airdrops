import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import airdrop_tracker as t  # noqa: E402

DATA = os.path.join(ROOT, "data", "airdrops.json")
README = os.path.join(ROOT, "README.md")
UTC = timezone.utc


def run_cli(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = t.main(list(args))
    return code, buf.getvalue()


class SchemaTests(unittest.TestCase):
    def setUp(self):
        with open(DATA, encoding="utf-8") as fh:
            self.raw = json.load(fh)
        self.entries = self.raw["airdrops"]

    def test_data_is_valid(self):
        self.assertEqual(t.validate(self.entries), [])
        self.assertGreaterEqual(len(self.entries), 10)

    def test_required_fields_present(self):
        for e in self.entries:
            for f in t.REQUIRED_FIELDS:
                self.assertIn(f, e, f"{e.get('id')} missing {f}")

    def test_only_free_and_green_or_yellow(self):
        for e in self.entries:
            self.assertEqual(e["cost"], "Free")
            self.assertIn(e["risk"], ("green", "yellow"))
            self.assertIn(e["category"], t.CATEGORIES)

    def test_cashmere_not_listed_as_free(self):
        blob = json.dumps(self.raw).lower()
        self.assertNotIn("cashmere", blob)

    def test_genlayer_early_claim_warning(self):
        gen = [e for e in self.entries if e["id"] == "genlayer-gen"][0]
        self.assertIn("80%", gen["notes_en"])
        self.assertEqual(gen["status"], "check-only")

    def test_detects_bad_entries(self):
        bad = dict(self.entries[0], cost="Paid", risk="red", official_url="http://x")
        problems = t.validate([bad, bad])
        self.assertTrue(any("cost" in p for p in problems))
        self.assertTrue(any("risk" in p for p in problems))
        self.assertTrue(any("duplicate" in p for p in problems))

    def test_deadline_wib_matches_utc(self):
        for e in self.entries:
            if e.get("deadline_utc") and e.get("deadline_precision") == "datetime":
                dt = t.parse_utc(e["deadline_utc"]).astimezone(t.WIB)
                self.assertIn(dt.strftime("%H:%M"), e["deadline_wib"], e["id"])
                self.assertIn(dt.strftime("%Y-%m-%d"), e["deadline_wib"], e["id"])


class CountdownTests(unittest.TestCase):
    def test_days_hours(self):
        now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
        _, s = t.countdown(datetime(2026, 12, 28, 13, 30, tzinfo=UTC), now)
        self.assertEqual(s, "6d 4h")

    def test_hours_minutes(self):
        now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
        _, s = t.countdown(now + timedelta(hours=5, minutes=20), now)
        self.assertEqual(s, "5h 20m")

    def test_ended(self):
        now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
        _, s = t.countdown(now - timedelta(minutes=1), now)
        self.assertEqual(s, "ended")

    def test_urgent_window(self):
        now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
        self.assertTrue(t.is_urgent(now + timedelta(hours=71), now))
        self.assertTrue(t.is_urgent(now + timedelta(hours=72), now))
        self.assertFalse(t.is_urgent(now + timedelta(hours=73), now))
        self.assertFalse(t.is_urgent(now - timedelta(hours=1), now))

    def test_deadlines_output_marks_urgent(self):
        entries = t.load_data(DATA)
        now = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)  # Rivermas ends Dec 25 -> <72h
        out = t.cmd_deadlines(entries, now=now)
        line = [l for l in out.splitlines() if "Rivermas" in l][0]
        self.assertIn("URGENT", line)
        ondo = [l for l in out.splitlines() if "Ondo" in l][0]
        self.assertNotIn("URGENT", ondo)

    def test_deadlines_hides_ended_by_default(self):
        entries = t.load_data(DATA)
        now = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
        out = t.cmd_deadlines(entries, now=now)
        self.assertNotIn("Ondo", out)
        self.assertIn("Ondo", t.cmd_deadlines(entries, now=now, include_ended=True))

    def test_milestone_shown_before_it_passes(self):
        entries = t.load_data(DATA)
        before = t.cmd_deadlines(entries, now=datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
        after = t.cmd_deadlines(entries, now=datetime(2026, 12, 24, 9, 0, tzinfo=UTC))
        self.assertIn("Cards start opening", before)
        self.assertNotIn("Upcoming milestones", after)


class ReadmeTests(unittest.TestCase):
    def test_render_table_has_all_entries(self):
        entries = t.load_data(DATA)
        table = t.render_table(entries, now=datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
        for e in entries:
            self.assertIn(e["name"], table)
        self.assertIn("| Project |", table)

    def test_render_readme_replaces_between_markers(self):
        entries = t.load_data(DATA)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "README.md")
            shutil.copy(README, path)
            now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
            t.render_readme(entries, path, now=now)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual(text.count(t.TABLE_START), 1)
            self.assertEqual(text.count(t.TABLE_END), 1)
            self.assertIn("Nillion Secret Santa", text)
            self.assertIn("Countdown as of 2026-12-22 09:00 UTC", text)
            self.assertFalse(t.render_readme(entries, path, now=now), "second render should be a no-op")
            self.assertTrue(text.startswith("# "), "header kept")

    def test_repo_readme_is_current_except_countdown(self):
        with open(README, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(t.TABLE_START, text)
        for e in t.load_data(DATA):
            self.assertIn(e["name"], text)


class RpcTests(unittest.TestCase):
    def test_check_rpc_with_fake_fetcher(self):
        entries = t.load_data(DATA)

        def fake(url, timeout):
            if "push" in url:
                raise TimeoutError("timed out")
            return 1234567

        out, ok = t.cmd_check_rpc(entries, fetcher=fake)
        self.assertFalse(ok)
        self.assertIn("block 1,234,567", out)
        self.assertIn("unavailable", out)
        self.assertIn(t.CHANNEL_URL, out)


class CliTests(unittest.TestCase):
    def test_list_filters_and_footer(self):
        code, out = run_cli("list", "--category", "testnet")
        self.assertEqual(code, 0)
        self.assertIn("Elyon", out)
        self.assertNotIn("Ondo", out)
        self.assertTrue(out.rstrip().endswith("never pay to claim."))
        self.assertIn("https://t.me/airdropkunid", out)

    def test_list_indonesian(self):
        code, out = run_cli("list", "--lang", "id", "--risk", "yellow")
        self.assertEqual(code, 0)
        self.assertIn("Batas", out)
        self.assertIn("StandX", out)

    def test_deadlines_and_validate(self):
        for cmd in ("deadlines", "validate"):
            code, out = run_cli(cmd)
            self.assertEqual(code, 0)
            self.assertIn("https://t.me/airdropkunid", out)


if __name__ == "__main__":
    unittest.main()
