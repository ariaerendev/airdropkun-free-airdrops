#!/usr/bin/env python3
"""AirdropKUN channel auto-poster (Telegram Bot API, stdlib only).

Formats verified, free entries from data/airdrops.json into the AirdropKUN
channel post style and posts them to TELEGRAM_CHANNEL_ID.

Examples:
  python3 telegram_bot/autopost.py --dry-run                 # print next post, send nothing
  python3 telegram_bot/autopost.py --dry-run --id river-s6   # preview one entry
  python3 telegram_bot/autopost.py --id river-s6             # post one entry
  python3 telegram_bot/autopost.py                           # post the next unposted active entry

Safety: only entries with cost "Free" and risk green/yellow are ever formatted.
Ended entries are skipped. Posting is rate-limited by the posted log so the
same entry is not posted twice unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import airdrop_tracker as tracker  # noqa: E402

CHANNEL_URL = "https://t.me/airdropkunid"
COMMUNITY_URL = "https://t.me/airdropkuncommunity"
DEFAULT_LOG = os.path.join(HERE, ".posted.json")
MAX_LEN = 4096

CATEGORY_EMOJI = {"claim": "🎁", "campaign": "🎄", "testnet": "🧪"}


def load_env_file(path: str) -> None:
    """Minimal .env loader (KEY=VALUE lines). Does not override existing env."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def is_postable(entry: dict, now: datetime) -> bool:
    if str(entry.get("cost", "")).lower() != "free" or entry.get("risk") not in ("green", "yellow"):
        return False
    dt = tracker.parse_utc(entry.get("deadline_utc"))
    return dt is None or dt > now


def deadline_line(entry: dict) -> str | None:
    dt = tracker.parse_utc(entry.get("deadline_utc"))
    if dt is None:
        return None
    if entry.get("deadline_precision") == "date":
        return f"⏱ Ends {dt.astimezone(tracker.WIB).strftime('%b %d, %Y')} (exact time TBA)"
    return (f"⏱ Ends {dt.strftime('%b %d, %H:%M')} UTC "
            f"({dt.astimezone(tracker.WIB).strftime('%b %d, %H:%M')} WIB)")


def format_post(entry: dict, now: datetime | None = None) -> str:
    now = now or tracker.now_utc()
    if str(entry.get("cost", "")).lower() != "free":
        raise ValueError(f"{entry.get('id')}: refusing to format a non-free entry")
    badge = tracker.RISK_BADGE[entry["risk"]]
    emoji = CATEGORY_EMOJI.get(entry["category"], "🪂")
    dt = tracker.parse_utc(entry.get("deadline_utc"))
    hook = entry["name"]
    if dt is not None:
        _, left = tracker.countdown(dt, now)
        if left != "ended":
            hook = f"{entry['name']}: {left} left"
    lines = [f"{emoji} {hook}", "", entry["notes_en"], ""]
    dl = deadline_line(entry)
    if dl:
        lines.append(dl)
    if entry.get("milestone_utc"):
        m = tracker.parse_utc(entry["milestone_utc"])
        if m > now:
            lines.append(f"📌 {entry['milestone_label']}")
    lines.append(f"🔗 Official: {entry['official_url']}")
    lines.append("")
    lines.append(f"KUN Verified ✅ · Risk {badge} · Free, no payment needed")
    lines.append("⚠️ Only use the official link. Never share your seed phrase or private key, and never pay to claim.")
    lines.append("")
    lines.append("Already joined? Forward this to a friend who farms airdrops 👇")
    lines.append(f"📢 {CHANNEL_URL} · 💬 {COMMUNITY_URL}")
    lines.append("")
    lines.append(f"🇮🇩 {entry['notes_id']}")
    text = "\n".join(lines)
    if len(text) > MAX_LEN:
        raise ValueError(f"{entry.get('id')}: post is {len(text)} chars, over Telegram's {MAX_LEN} limit")
    return text


def load_posted(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def save_posted(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)


def pick_next(entries: list[dict], posted: dict, now: datetime) -> dict | None:
    active = [e for e in entries if is_postable(e, now) and e["id"] not in posted]
    if not active:
        return None
    return tracker.sort_by_deadline(active, now)[0]


def send_message(token: str, chat_id: str, text: str) -> dict:
    data = urllib.parse.urlencode({
        "chat_id": chat_id, "text": text, "disable_web_page_preview": "true",
    }).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = json.loads(exc.read().decode() or "{}")
    if not body.get("ok"):
        raise RuntimeError(f"sendMessage failed: {body.get('description', 'unknown error')}")
    return body["result"]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Post verified free airdrops to the AirdropKUN Telegram channel")
    p.add_argument("--dry-run", action="store_true", help="print the post instead of sending it")
    p.add_argument("--id", help="airdrop id from data/airdrops.json")
    p.add_argument("--all", action="store_true", help="with --dry-run: preview every active entry")
    p.add_argument("--force", action="store_true", help="allow posting an entry that was already posted")
    p.add_argument("--data", default=tracker.DEFAULT_DATA)
    p.add_argument("--log", default=DEFAULT_LOG, help="JSON file recording posted ids")
    args = p.parse_args(argv)

    load_env_file(os.path.join(HERE, ".env"))
    try:
        entries = tracker.load_data(args.data)
    except tracker.DataError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 2
    now = tracker.now_utc()
    posted = load_posted(args.log)

    if args.all and args.dry_run:
        chosen = [e for e in tracker.sort_by_deadline(entries, now) if is_postable(e, now)]
    elif args.id:
        match = [e for e in entries if e["id"] == args.id]
        if not match:
            print(f"Unknown id '{args.id}'. Known: {', '.join(e['id'] for e in entries)}", file=sys.stderr)
            return 2
        chosen = match
    else:
        nxt = pick_next(entries, posted, now)
        chosen = [nxt] if nxt else []

    if not chosen:
        print("Nothing new to post.")
        return 0

    for e in chosen:
        if not is_postable(e, now):
            print(f"Skipping {e['id']}: ended or not free/verified.", file=sys.stderr)
            if len(chosen) == 1:
                return 1
            continue
        text = format_post(e, now)
        if args.dry_run:
            print(f"----- DRY RUN: {e['id']} -> {os.environ.get('TELEGRAM_CHANNEL_ID', '@airdropkunid')} -----")
            print(text)
            print()
            continue
        if e["id"] in posted and not args.force:
            print(f"{e['id']} was already posted at {posted[e['id']]}. Use --force to post again.")
            return 1
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        channel = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
        if not token or not channel:
            print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHANNEL_ID (see telegram_bot/.env.example), "
                  "or use --dry-run.", file=sys.stderr)
            return 2
        result = send_message(token, channel, text)
        posted[e["id"]] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        save_posted(args.log, posted)
        print(f"Posted {e['id']} to {channel} (message_id {result.get('message_id')}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
