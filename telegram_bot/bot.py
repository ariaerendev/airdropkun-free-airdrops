#!/usr/bin/env python3
"""AirdropKUN referral & invite-leaderboard bot (Telegram Bot API, stdlib only).

How it works
- /start ref_<user_id>  : a NEW user who opens the bot through someone's invite
  link is attributed to that inviter (pending until the join is verified).
- Join verification     : when the bot is an admin of the channel/community and
  receives chat_member updates, a pending referral becomes "verified" once the
  invited user actually joins @airdropkunid or @airdropkuncommunity.
  If the invited user leaves, the referral stops counting.
- /invite               : personal invite link + rules.
- /leaderboard, /mystats: top inviters and your own stats.

Anti-abuse: self-referrals are ignored; each user can be attributed only once
(first inviter wins); users who already started the bot before cannot be
re-attributed; duplicate join events never double-count.

This bot never adds members, scrapes users, or sends unsolicited messages.

Environment: TELEGRAM_BOT_TOKEN (required), BOT_USERNAME (optional),
TRACKED_CHATS (optional, default "@airdropkunid,@airdropkuncommunity"),
REFERRAL_DB (optional, default "referrals.db").
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

CHANNEL_URL = "https://t.me/airdropkunid"
COMMUNITY_URL = "https://t.me/airdropkuncommunity"
DEFAULT_TRACKED = "@airdropkunid,@airdropkuncommunity"
MEMBER_STATUSES = {"member", "administrator", "creator"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    referred_by INTEGER,
    first_seen  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS referrals (
    invitee_id  INTEGER PRIMARY KEY,
    referrer_id INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',   -- pending | verified | left
    created_at  TEXT NOT NULL,
    verified_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_referrals_referrer ON referrals (referrer_id, status);
CREATE TABLE IF NOT EXISTS memberships (
    user_id  INTEGER NOT NULL,
    chat_key TEXT NOT NULL,
    status   TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, chat_key)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ReferralStore:
    def __init__(self, path: str = "referrals.db"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---- users -------------------------------------------------------
    def get_user(self, user_id: int):
        return self.conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

    def _touch_user(self, user: dict) -> bool:
        """Insert the user if new. Returns True if the user is new."""
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name, first_seen) VALUES (?,?,?,?)",
            (user["id"], user.get("username"), user.get("first_name"), _now()),
        )
        is_new = cur.rowcount == 1
        if not is_new:
            self.conn.execute(
                "UPDATE users SET username=?, first_name=? WHERE user_id=?",
                (user.get("username"), user.get("first_name"), user["id"]),
            )
        return is_new

    # ---- referrals ---------------------------------------------------
    def register_start(self, user: dict, referrer_id: int | None) -> str:
        """Handle /start. Returns one of: organic, attributed, self_referral,
        already_registered, invalid_referrer."""
        uid = int(user["id"])
        is_new = self._touch_user(user)
        result = "organic"
        if referrer_id is not None:
            if referrer_id == uid:
                result = "self_referral"
            elif not is_new:
                result = "already_registered"
            elif self.conn.execute("SELECT 1 FROM referrals WHERE invitee_id=?", (uid,)).fetchone():
                result = "already_registered"
            else:
                # Make sure the referrer exists so names show on the leaderboard.
                self.conn.execute(
                    "INSERT OR IGNORE INTO users (user_id, first_seen) VALUES (?,?)",
                    (referrer_id, _now()),
                )
                self.conn.execute(
                    "INSERT INTO referrals (invitee_id, referrer_id, status, created_at) VALUES (?,?, 'pending', ?)",
                    (uid, referrer_id, _now()),
                )
                self.conn.execute("UPDATE users SET referred_by=? WHERE user_id=?", (referrer_id, uid))
                result = "attributed"
        self.conn.commit()
        # If the invitee was already seen joining a tracked chat, verify now.
        if result == "attributed" and self.is_member_anywhere(uid):
            self._set_referral_status(uid, "verified")
        return result

    def _set_referral_status(self, invitee_id: int, status: str) -> None:
        if status == "verified":
            self.conn.execute(
                "UPDATE referrals SET status='verified', verified_at=COALESCE(verified_at, ?) WHERE invitee_id=?",
                (_now(), invitee_id),
            )
        else:
            self.conn.execute("UPDATE referrals SET status=? WHERE invitee_id=?", (status, invitee_id))
        self.conn.commit()

    def is_member_anywhere(self, user_id: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM memberships WHERE user_id=? AND status IN ('member','administrator','creator') LIMIT 1",
            (user_id,),
        ).fetchone()
        return row is not None

    def record_membership(self, user_id: int, chat_key: str, status: str, is_member: bool | None = None) -> str | None:
        """Store a chat_member change and update the referral status.
        Returns the new referral status, or None if the user was not referred."""
        member = status in MEMBER_STATUSES or (status == "restricted" and bool(is_member))
        norm = "member" if member else "left"
        self.conn.execute(
            "INSERT INTO memberships (user_id, chat_key, status, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id, chat_key) DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at",
            (user_id, str(chat_key).lower(), norm, _now()),
        )
        self.conn.commit()
        ref = self.conn.execute("SELECT status FROM referrals WHERE invitee_id=?", (user_id,)).fetchone()
        if ref is None:
            return None
        if self.is_member_anywhere(user_id):
            new = "verified"
        else:
            new = "left" if ref["status"] in ("verified", "left") else "pending"
        if new != ref["status"]:
            self._set_referral_status(user_id, new)
        return new

    def stats(self, user_id: int) -> dict:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) AS n FROM referrals WHERE referrer_id=? GROUP BY status", (user_id,)
        ).fetchall()
        out = {"verified": 0, "pending": 0, "left": 0}
        for r in rows:
            out[r["status"]] = r["n"]
        return out

    def leaderboard(self, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT r.referrer_id AS user_id, u.username, u.first_name,
                   SUM(CASE WHEN r.status='verified' THEN 1 ELSE 0 END) AS verified,
                   SUM(CASE WHEN r.status='pending'  THEN 1 ELSE 0 END) AS pending
            FROM referrals r LEFT JOIN users u ON u.user_id = r.referrer_id
            GROUP BY r.referrer_id
            HAVING verified > 0 OR pending > 0
            ORDER BY verified DESC, pending DESC, MIN(r.created_at) ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def rank(self, user_id: int) -> int | None:
        board = self.leaderboard(limit=100000)
        for i, row in enumerate(board, 1):
            if row["user_id"] == user_id:
                return i
        return None


def parse_start_payload(text: str) -> int | None:
    """'/start ref_123' -> 123; otherwise None."""
    parts = (text or "").split(maxsplit=1)
    if len(parts) < 2:
        return None
    payload = parts[1].strip()
    if payload.startswith("ref_") and payload[4:].isdigit():
        return int(payload[4:])
    return None


def invite_link(bot_username: str, user_id: int) -> str:
    return f"https://t.me/{bot_username.lstrip('@')}?start=ref_{user_id}"


def display_name(row: dict) -> str:
    if row.get("username"):
        return "@" + row["username"]
    if row.get("first_name"):
        return row["first_name"]
    return f"User {row['user_id']}"


def welcome_text(result: str) -> str:
    base = (
        "🪂 Welcome to AirdropKUN!\n\n"
        "We share verified, FREE airdrops only, with a risk score on every post (🟢 🟡).\n"
        f"📢 Channel: {CHANNEL_URL}\n"
        f"💬 Community: {COMMUNITY_URL}\n\n"
        "Invite friends with /invite and climb the /leaderboard.\n\n"
        "🇮🇩 Selamat datang! Airdrop gratis & terverifikasi tiap hari di channel kami. "
        "Ajak teman lewat /invite.\n\n"
        "⚠️ We never ask for your seed phrase, private key, or any payment."
    )
    extra = {
        "attributed": "\n\n✅ Your invite was recorded. Join the channel to make it count!",
        "self_referral": "\n\n🙃 You can't invite yourself, but you can share your link with friends: /invite",
    }.get(result, "")
    return base + extra


def invite_text(bot_username: str, user_id: int, stats: dict) -> str:
    return (
        "🔗 Your personal invite link:\n"
        f"{invite_link(bot_username, user_id)}\n\n"
        "How points work:\n"
        "1. Share your link with friends.\n"
        "2. They open the bot with your link (+1 pending).\n"
        f"3. They join {CHANNEL_URL} or {COMMUNITY_URL} → your invite is verified (+1 point).\n"
        "If a friend leaves, the invite stops counting. Self-invites and repeat joins don't count.\n\n"
        f"Your invites: ✅ {stats['verified']} verified · ⏳ {stats['pending']} pending\n\n"
        "🇮🇩 Bagikan link ini ke teman. Undangan dihitung sah setelah temanmu join channel."
    )


def leaderboard_text(rows: list[dict]) -> str:
    if not rows:
        return "🏆 Leaderboard is empty so far. Be the first: /invite\n\n🇮🇩 Belum ada yang ngajak teman. Jadi yang pertama: /invite"
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 AirdropKUN invite leaderboard", ""]
    for i, r in enumerate(rows, 1):
        prefix = medals[i - 1] if i <= 3 else f"{i}."
        lines.append(f"{prefix} {display_name(r)}: ✅ {r['verified']} verified · ⏳ {r['pending']} pending")
    lines.append("")
    lines.append("Get your link: /invite")
    return "\n".join(lines)


def mystats_text(stats: dict, rank: int | None) -> str:
    rank_s = f"#{rank}" if rank else "unranked"
    return (
        "📊 Your invite stats\n"
        f"✅ Verified: {stats['verified']}\n"
        f"⏳ Pending (started bot, not joined yet): {stats['pending']}\n"
        f"↩️ Left: {stats['left']}\n"
        f"🏅 Rank: {rank_s}\n\n"
        "Invite more: /invite"
    )


def chat_key(chat: dict) -> str:
    if chat.get("username"):
        return "@" + chat["username"].lower()
    return str(chat.get("id"))


class Bot:
    def __init__(self, store: ReferralStore, bot_username: str = "airdropkun_bot",
                 tracked_chats: list[str] | None = None):
        self.store = store
        self.bot_username = bot_username.lstrip("@")
        tracked = tracked_chats if tracked_chats is not None else DEFAULT_TRACKED.split(",")
        self.tracked = {t.strip().lower() for t in tracked if t.strip()}

    def handle_update(self, update: dict) -> list[tuple[int, str]]:
        """Return a list of (chat_id, text) replies. Pure logic, no network."""
        replies: list[tuple[int, str]] = []
        msg = update.get("message")
        if msg and "text" in msg and msg.get("chat", {}).get("type") == "private":
            user = msg.get("from") or {}
            if user.get("is_bot"):
                return replies
            chat_id = msg["chat"]["id"]
            text = msg["text"].strip()
            cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
            uid = int(user["id"])
            if cmd == "/start":
                result = self.store.register_start(user, parse_start_payload(text))
                replies.append((chat_id, welcome_text(result)))
            elif cmd == "/invite":
                self.store.register_start(user, None)
                replies.append((chat_id, invite_text(self.bot_username, uid, self.store.stats(uid))))
            elif cmd == "/leaderboard":
                replies.append((chat_id, leaderboard_text(self.store.leaderboard())))
            elif cmd == "/mystats":
                replies.append((chat_id, mystats_text(self.store.stats(uid), self.store.rank(uid))))
            elif cmd == "/help":
                replies.append((chat_id, "Commands: /start /invite /leaderboard /mystats\n" + CHANNEL_URL))
            elif cmd:
                replies.append((chat_id, "Unknown command. Try /invite or /leaderboard."))
        cm = update.get("chat_member")
        if cm:
            key = chat_key(cm.get("chat", {}))
            chat_id_s = str(cm.get("chat", {}).get("id"))
            if not self.tracked or key in self.tracked or chat_id_s in self.tracked:
                new = cm.get("new_chat_member", {})
                target = new.get("user", {})
                if target and not target.get("is_bot"):
                    self.store.record_membership(
                        int(target["id"]), key, new.get("status", "left"), new.get("is_member")
                    )
        return replies


# ------------------------------------------------------------ Telegram API

class TelegramAPI:
    def __init__(self, token: str):
        self.base = f"https://api.telegram.org/bot{token}/"

    def call(self, method: str, **params):
        data = urllib.parse.urlencode(
            {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items() if v is not None}
        ).encode()
        req = urllib.request.Request(self.base + method, data=data)
        try:
            with urllib.request.urlopen(req, timeout=70) as resp:
                body = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            body = json.loads(exc.read().decode() or "{}")
        if not body.get("ok"):
            raise RuntimeError(f"{method} failed: {body.get('description', 'unknown error')}")
        return body["result"]


def run_polling(token: str) -> None:
    api = TelegramAPI(token)
    me = api.call("getMe")
    username = os.environ.get("BOT_USERNAME") or me["username"]
    tracked = os.environ.get("TRACKED_CHATS", DEFAULT_TRACKED).split(",")
    store = ReferralStore(os.environ.get("REFERRAL_DB", "referrals.db"))
    bot = Bot(store, username, tracked)
    print(f"Bot @{username} running. Tracked chats: {', '.join(t.strip() for t in tracked)}")
    offset = None
    while True:
        try:
            updates = api.call(
                "getUpdates", offset=offset, timeout=50,
                allowed_updates=["message", "chat_member"],
            )
        except Exception as exc:
            print(f"getUpdates error: {exc}", file=sys.stderr)
            time.sleep(5)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                for chat_id, text in bot.handle_update(upd):
                    api.call("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview=True)
            except Exception as exc:
                print(f"update {upd.get('update_id')} error: {exc}", file=sys.stderr)


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set. See telegram_bot/README.md", file=sys.stderr)
        return 2
    try:
        run_polling(token)
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
