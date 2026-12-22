import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "telegram_bot"))

import airdrop_tracker as tracker  # noqa: E402
from telegram_bot import bot as botmod  # noqa: E402
import autopost  # noqa: E402

UTC = timezone.utc


def user(uid, name="u"):
    return {"id": uid, "first_name": name, "username": f"{name}{uid}"}


def start(uid, payload=None, name="u"):
    text = "/start" + (f" {payload}" if payload else "")
    return {"message": {"text": text, "from": user(uid, name), "chat": {"id": uid, "type": "private"}}}


def cmd(uid, text):
    return {"message": {"text": text, "from": user(uid), "chat": {"id": uid, "type": "private"}}}


def member_update(uid, status, chat="@airdropkunid", is_member=None):
    new = {"user": user(uid), "status": status}
    if is_member is not None:
        new["is_member"] = is_member
    return {"chat_member": {"chat": {"id": -100123, "username": chat.lstrip("@")}, "new_chat_member": new}}


class ReferralTests(unittest.TestCase):
    def setUp(self):
        self.store = botmod.ReferralStore(":memory:")
        self.bot = botmod.Bot(self.store, "airdropkun_bot")

    def tearDown(self):
        self.store.close()

    def test_parse_payload(self):
        self.assertEqual(botmod.parse_start_payload("/start ref_42"), 42)
        self.assertIsNone(botmod.parse_start_payload("/start"))
        self.assertIsNone(botmod.parse_start_payload("/start hello"))
        self.assertIsNone(botmod.parse_start_payload("/start ref_abc"))

    def test_start_reply_has_channel_link(self):
        replies = self.bot.handle_update(start(1))
        self.assertEqual(len(replies), 1)
        self.assertEqual(replies[0][0], 1)
        self.assertIn("https://t.me/airdropkunid", replies[0][1])

    def test_referral_attribution_and_verification(self):
        self.bot.handle_update(start(1, name="alice"))
        self.bot.handle_update(start(2, "ref_1", name="bob"))
        self.assertEqual(self.store.stats(1), {"verified": 0, "pending": 1, "left": 0})
        self.bot.handle_update(member_update(2, "member"))
        self.assertEqual(self.store.stats(1)["verified"], 1)
        self.assertEqual(self.store.stats(1)["pending"], 0)

    def test_self_referral_ignored(self):
        self.bot.handle_update(start(5, "ref_5"))
        self.assertEqual(self.store.stats(5)["pending"], 0)
        self.assertEqual(self.store.leaderboard(), [])

    def test_duplicate_start_not_reattributed(self):
        self.bot.handle_update(start(2))  # bob joins organically first
        self.bot.handle_update(start(2, "ref_1"))  # later uses someone's link
        self.bot.handle_update(start(2, "ref_3"))
        self.assertEqual(self.store.leaderboard(), [])

    def test_first_inviter_wins(self):
        self.bot.handle_update(start(2, "ref_1"))
        self.bot.handle_update(start(2, "ref_9"))
        self.assertEqual(self.store.stats(1)["pending"], 1)
        self.assertEqual(self.store.stats(9)["pending"], 0)

    def test_duplicate_join_events_do_not_double_count(self):
        self.bot.handle_update(start(2, "ref_1"))
        for _ in range(3):
            self.bot.handle_update(member_update(2, "member"))
        self.bot.handle_update(member_update(2, "left"))
        self.bot.handle_update(member_update(2, "member"))  # rejoin
        self.assertEqual(self.store.stats(1)["verified"], 1)

    def test_leaving_stops_counting(self):
        self.bot.handle_update(start(2, "ref_1"))
        self.bot.handle_update(member_update(2, "member"))
        self.bot.handle_update(member_update(2, "left"))
        self.assertEqual(self.store.stats(1), {"verified": 0, "pending": 0, "left": 1})
        self.assertEqual(self.store.leaderboard(), [])

    def test_member_in_community_counts_and_untracked_chat_ignored(self):
        self.bot.handle_update(start(2, "ref_1"))
        self.bot.handle_update(member_update(2, "member", chat="@someotherchannel"))
        self.assertEqual(self.store.stats(1)["verified"], 0)
        self.bot.handle_update(member_update(2, "member", chat="@airdropkuncommunity"))
        self.assertEqual(self.store.stats(1)["verified"], 1)

    def test_join_before_start_is_verified_on_attribution(self):
        self.bot.handle_update(member_update(2, "member"))
        self.bot.handle_update(start(2, "ref_1"))
        self.assertEqual(self.store.stats(1)["verified"], 1)

    def test_invite_leaderboard_mystats_commands(self):
        self.bot.handle_update(start(1, name="alice"))
        for invitee in (2, 3, 4):
            self.bot.handle_update(start(invitee, "ref_1"))
        self.bot.handle_update(member_update(2, "member"))
        self.bot.handle_update(start(6, "ref_7"))
        self.bot.handle_update(member_update(6, "member"))

        invite = self.bot.handle_update(cmd(1, "/invite"))[0][1]
        self.assertIn("https://t.me/airdropkun_bot?start=ref_1", invite)
        board = self.bot.handle_update(cmd(1, "/leaderboard"))[0][1]
        self.assertIn("✅ 1 verified · ⏳ 2 pending", board)
        self.assertLess(board.index("@u1"), board.index("User 7"))  # /invite refreshes the username
        stats = self.bot.handle_update(cmd(1, "/mystats"))[0][1]
        self.assertIn("Verified: 1", stats)
        self.assertIn("Rank: #1", stats)

    def test_group_messages_ignored(self):
        upd = {"message": {"text": "/start", "from": user(1), "chat": {"id": -5, "type": "group"}}}
        self.assertEqual(self.bot.handle_update(upd), [])

    def test_persists_to_sqlite_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.db")
            s = botmod.ReferralStore(path)
            botmod.Bot(s, "b").handle_update(start(2, "ref_1"))
            s.close()
            s2 = botmod.ReferralStore(path)
            self.assertEqual(s2.stats(1)["pending"], 1)
            s2.close()


class AutopostTests(unittest.TestCase):
    def setUp(self):
        self.entries = tracker.load_data(tracker.DEFAULT_DATA)
        self.now = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)

    def test_format_contains_brand_elements(self):
        e = [x for x in self.entries if x["id"] == "ondo-perps-s1"][0]
        text = autopost.format_post(e, self.now)
        for needle in ("KUN Verified ✅", "🟡", "Free", "https://ondo.foundation",
                       "https://t.me/airdropkunid", "Forward", "🇮🇩", "seed phrase",
                       "13:30 UTC", "20:30 WIB"):
            self.assertIn(needle, text)
        self.assertLessEqual(len(text), 4096)

    def test_all_entries_format_under_limit(self):
        for e in self.entries:
            self.assertLessEqual(len(autopost.format_post(e, self.now)), 4096, e["id"])

    def test_refuses_non_free(self):
        bad = dict(self.entries[0], cost="0.0072 ETH")
        with self.assertRaises(ValueError):
            autopost.format_post(bad, self.now)

    def test_pick_next_skips_posted_and_ended(self):
        first = autopost.pick_next(self.entries, {}, self.now)
        self.assertEqual(first["id"], "river-rivermas-challenge")
        second = autopost.pick_next(self.entries, {first["id"]: "x"}, self.now)
        self.assertNotEqual(second["id"], first["id"])
        later = datetime(2027, 2, 1, tzinfo=UTC)
        nxt = autopost.pick_next(self.entries, {}, later)
        self.assertIsNone(nxt.get("deadline_utc") if nxt else None)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = autopost.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_by_id(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "posted.json")
            code, out, _ = self.run_cli("--dry-run", "--id", "river-s6", "--log", log)
            self.assertEqual(code, 0)
            self.assertIn("DRY RUN", out)
            self.assertIn("River S6", out)
            self.assertFalse(os.path.exists(log), "dry-run must not write the posted log")

    def test_dry_run_all(self):
        code, out, _ = self.run_cli("--dry-run", "--all")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out.count("DRY RUN"), 10)

    def test_unknown_id(self):
        code, _, err = self.run_cli("--dry-run", "--id", "nope")
        self.assertEqual(code, 2)
        self.assertIn("Unknown id", err)

    def test_real_post_without_token_fails_cleanly(self):
        old = {k: os.environ.pop(k, None) for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHANNEL_ID")}
        orig = autopost.load_env_file
        autopost.load_env_file = lambda p: None
        try:
            with tempfile.TemporaryDirectory() as d:
                code, _, err = self.run_cli("--id", "river-s6", "--log", os.path.join(d, "p.json"))
            self.assertEqual(code, 2)
            self.assertIn("TELEGRAM_BOT_TOKEN", err)
        finally:
            autopost.load_env_file = orig
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
