#!/usr/bin/env python3
"""AirdropKUN free airdrop tracker CLI (Python 3 standard library only).

Commands:
  list           List verified free airdrops (--category, --risk, --lang en|id)
  deadlines      Countdown to each claim deadline; <72h items are marked URGENT
  check-rpc      Read-only eth_blockNumber health check for public testnet RPCs
  render-readme  Refresh the live table in README.md from data/airdrops.json

Data: data/airdrops.json (only free, verified entries). Channel: https://t.me/airdropkunid
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.join(BASE_DIR, "data", "airdrops.json")
DEFAULT_README = os.path.join(BASE_DIR, "README.md")

CHANNEL_URL = "https://t.me/airdropkunid"
COMMUNITY_URL = "https://t.me/airdropkuncommunity"
WIB = timezone(timedelta(hours=7), "WIB")
URGENT_HOURS = 72

TABLE_START = "<!-- AIRDROP_TABLE_START -->"
TABLE_END = "<!-- AIRDROP_TABLE_END -->"

CATEGORIES = ("claim", "campaign", "testnet")
RISKS = ("green", "yellow")
RISK_BADGE = {"green": "🟢", "yellow": "🟡"}
REQUIRED_FIELDS = (
    "id", "name", "category", "status", "deadline_utc", "deadline_wib",
    "risk", "cost", "official_url", "notes_en", "notes_id", "verified_source",
)


class DataError(ValueError):
    """Raised when data/airdrops.json is malformed or fails validation."""


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate(entries: list[dict]) -> list[str]:
    """Return a list of validation problems (empty list means valid)."""
    problems: list[str] = []
    seen: set[str] = set()
    for i, e in enumerate(entries):
        label = e.get("id", f"#{i}")
        for f in REQUIRED_FIELDS:
            if f not in e:
                problems.append(f"{label}: missing field '{f}'")
        if e.get("id") in seen:
            problems.append(f"{label}: duplicate id")
        seen.add(e.get("id"))
        if e.get("category") not in CATEGORIES:
            problems.append(f"{label}: invalid category {e.get('category')!r}")
        if e.get("risk") not in RISKS:
            problems.append(f"{label}: invalid risk {e.get('risk')!r} (only green/yellow)")
        if str(e.get("cost", "")).lower() != "free":
            problems.append(f"{label}: cost must be 'Free'")
        if not str(e.get("official_url", "")).startswith("https://"):
            problems.append(f"{label}: official_url must start with https://")
        try:
            parse_utc(e.get("deadline_utc"))
            parse_utc(e.get("milestone_utc"))
        except ValueError:
            problems.append(f"{label}: bad deadline/milestone datetime")
    return problems


def load_data(path: str = DEFAULT_DATA) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"cannot read {path}: {exc}") from exc
    entries = raw.get("airdrops") if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        raise DataError("expected a list of airdrops")
    problems = validate(entries)
    if problems:
        raise DataError("; ".join(problems))
    return entries


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def countdown(deadline: datetime, now: datetime) -> tuple[timedelta, str]:
    delta = deadline - now
    if delta.total_seconds() <= 0:
        return delta, "ended"
    days, rem = divmod(int(delta.total_seconds()), 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return delta, f"{days}d {hours}h"
    if hours:
        return delta, f"{hours}h {minutes}m"
    return delta, f"{minutes}m"


def is_urgent(deadline: datetime, now: datetime) -> bool:
    delta = deadline - now
    return timedelta(0) < delta <= timedelta(hours=URGENT_HOURS)


def fmt_times(dt: datetime) -> str:
    return f"{dt.strftime('%b %d, %Y %H:%M')} UTC ({dt.astimezone(WIB).strftime('%b %d %H:%M')} WIB)"


def deadline_label(entry: dict) -> str:
    dt = parse_utc(entry.get("deadline_utc"))
    if dt is None:
        return "no deadline"
    if entry.get("deadline_precision") == "date":
        return f"{dt.astimezone(WIB).strftime('%b %d, %Y')} (time TBA)"
    return fmt_times(dt)


def footer() -> str:
    return (
        "\n----------------------------------------\n"
        f"🪂 Daily verified free airdrops: {CHANNEL_URL}\n"
        f"💬 Community: {COMMUNITY_URL}\n"
        "⚠️ Free only. Never share your seed phrase or private key, and never pay to claim."
    )


def filter_entries(entries, category=None, risk=None):
    out = entries
    if category:
        out = [e for e in out if e["category"] == category]
    if risk:
        out = [e for e in out if e["risk"] == risk]
    return out


def sort_by_deadline(entries, now):
    def key(e):
        dt = parse_utc(e.get("deadline_utc"))
        if dt is None:
            return (2, datetime.max.replace(tzinfo=timezone.utc))
        return (0 if dt > now else 1, dt)
    return sorted(entries, key=key)


# ---------------------------------------------------------------- commands

def cmd_list(entries, category=None, risk=None, lang="en", now=None) -> str:
    now = now or now_utc()
    items = sort_by_deadline(filter_entries(entries, category, risk), now)
    idn = lang == "id"
    lines = ["AirdropKUN - Airdrop gratis terverifikasi" if idn else "AirdropKUN - Verified free airdrops"]
    if not items:
        lines.append("(tidak ada hasil)" if idn else "(no matches)")
    for e in items:
        dt = parse_utc(e.get("deadline_utc"))
        status = e["status"]
        if dt is not None and dt <= now:
            status = "ended"
        note = e["notes_id"] if idn else e["notes_en"]
        lines.append("")
        lines.append(f"{RISK_BADGE[e['risk']]} {e['name']}  [{e['category']} | {status} | {e['cost']}]")
        lines.append(f"   {'Batas' if idn else 'Deadline'}: {deadline_label(e)}")
        if e.get("milestone_label"):
            lines.append(f"   📌 {e['milestone_label']}")
        lines.append(f"   🔗 {e['official_url']}")
        lines.append(f"   {note}")
        lines.append(f"   {'Sumber' if idn else 'Source'}: {e['verified_source']}")
    lines.append(footer())
    return "\n".join(lines)


def cmd_deadlines(entries, now=None, include_ended=False) -> str:
    now = now or now_utc()
    lines = ["AirdropKUN - Claim deadline countdown", f"Now: {fmt_times(now)}", ""]
    dated = [e for e in entries if e.get("deadline_utc")]
    upcoming_milestones = [
        e for e in entries
        if e.get("milestone_utc") and parse_utc(e["milestone_utc"]) > now
    ]
    shown = 0
    for e in sort_by_deadline(dated, now):
        dt = parse_utc(e["deadline_utc"])
        delta, left = countdown(dt, now)
        ended = delta.total_seconds() <= 0
        if ended and not include_ended:
            continue
        flag = " ⏰ URGENT (<72h)" if is_urgent(dt, now) else ""
        approx = "~" if e.get("deadline_precision") == "date" else " "
        lines.append(f"{RISK_BADGE[e['risk']]} {left:>8} {approx}| {e['name']}{flag}")
        lines.append(f"             | ends {deadline_label(e)} | {e['official_url']}")
        shown += 1
    if not shown:
        lines.append("No upcoming deadlines.")
    if upcoming_milestones:
        lines.append("")
        lines.append("Upcoming milestones:")
        for e in upcoming_milestones:
            m = parse_utc(e["milestone_utc"])
            _, left = countdown(m, now)
            lines.append(f"  📌 in {left}: {e['name']} - {e['milestone_label']}")
    no_deadline = [e for e in entries if not e.get("deadline_utc")]
    if no_deadline:
        lines.append("")
        lines.append("No fixed deadline: " + ", ".join(e["name"] for e in no_deadline))
    lines.append("")
    lines.append("~ = exact closing time not announced; counted to end of day WIB.")
    lines.append(footer())
    return "\n".join(lines)


def rpc_block_number(rpc_url: str, timeout: float = 6.0) -> int:
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).encode()
    req = urllib.request.Request(
        rpc_url, data=payload, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "airdropkun-tracker/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode())
    if "result" not in body:
        raise ValueError(f"unexpected RPC response: {body!r}")
    return int(body["result"], 16)


def cmd_check_rpc(entries, timeout: float = 6.0, fetcher=rpc_block_number) -> tuple[str, bool]:
    targets = [e for e in entries if e.get("rpc_url")]
    lines = ["AirdropKUN - Public testnet RPC health (read-only eth_blockNumber)", ""]
    all_ok = True
    for e in targets:
        chain = f" chain {e['chain_id']}" if e.get("chain_id") else ""
        try:
            block = fetcher(e["rpc_url"], timeout)
            lines.append(f"✅ {e['name']}{chain}: block {block:,}  ({e['rpc_url']})")
        except Exception as exc:  # network errors, timeouts, bad JSON
            all_ok = False
            lines.append(f"❌ {e['name']}{chain}: unavailable ({type(exc).__name__}: {exc})  ({e['rpc_url']})")
    if not targets:
        lines.append("No RPC endpoints configured.")
    lines.append(footer())
    return "\n".join(lines), all_ok


def render_table(entries, now=None) -> str:
    now = now or now_utc()
    rows = [
        "| | Project | Type | Deadline (UTC) | Time left | Cost | Link |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in sort_by_deadline(entries, now):
        dt = parse_utc(e.get("deadline_utc"))
        if dt is None:
            deadline = "No fixed deadline"
            left = "ongoing" if e["category"] == "testnet" else "—"
        else:
            delta, left = countdown(dt, now)
            deadline = (dt.astimezone(WIB).strftime("%b %d, %Y") + " (time TBA)"
                        if e.get("deadline_precision") == "date"
                        else dt.strftime("%b %d, %Y %H:%M"))
            if delta.total_seconds() <= 0:
                left = "ended"
            elif is_urgent(dt, now):
                left = f"⏰ {left}"
        status = " (check only)" if e["status"] == "check-only" else ""
        rows.append(
            f"| {RISK_BADGE[e['risk']]} | {e['name']}{status} | {e['category']} | {deadline} | {left} "
            f"| {e['cost']} | [official]({e['official_url']}) |"
        )
    stamp = now.strftime("%Y-%m-%d %H:%M UTC")
    rows.append("")
    rows.append(f"_Table auto-generated from [`data/airdrops.json`](data/airdrops.json). Countdown as of {stamp}. "
                "🟢 low risk · 🟡 medium risk · ⏰ closes within 72h._")
    return "\n".join(rows)


def render_readme(entries, readme_path: str = DEFAULT_README, now=None) -> bool:
    """Replace content between markers. Returns True if the file changed."""
    with open(readme_path, encoding="utf-8") as fh:
        text = fh.read()
    if TABLE_START not in text or TABLE_END not in text:
        raise DataError(f"README markers {TABLE_START} / {TABLE_END} not found")
    start = text.index(TABLE_START) + len(TABLE_START)
    end = text.index(TABLE_END)
    new = text[:start] + "\n" + render_table(entries, now) + "\n" + text[end:]
    if new == text:
        return False
    with open(readme_path, "w", encoding="utf-8") as fh:
        fh.write(new)
    return True


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="AirdropKUN verified free airdrop tracker")
    p.add_argument("--data", default=DEFAULT_DATA, help="path to airdrops.json")
    sub = p.add_subparsers(dest="command", required=True)
    lp = sub.add_parser("list", help="list verified free airdrops")
    lp.add_argument("--category", choices=CATEGORIES)
    lp.add_argument("--risk", choices=RISKS)
    lp.add_argument("--lang", choices=("en", "id"), default="en")
    dp = sub.add_parser("deadlines", help="countdown to claim deadlines")
    dp.add_argument("--all", action="store_true", help="also show ended deadlines")
    rp = sub.add_parser("check-rpc", help="read-only testnet RPC health check")
    rp.add_argument("--timeout", type=float, default=6.0)
    mp = sub.add_parser("render-readme", help="update the live table in README.md")
    mp.add_argument("--readme", default=DEFAULT_README)
    sub.add_parser("validate", help="validate data/airdrops.json")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        entries = load_data(args.data)
    except DataError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 2
    code = 0
    if args.command == "list":
        print(cmd_list(entries, args.category, args.risk, args.lang))
    elif args.command == "deadlines":
        print(cmd_deadlines(entries, include_ended=args.all))
    elif args.command == "check-rpc":
        out, ok = cmd_check_rpc(entries, args.timeout)
        print(out)
        code = 0 if ok else 1
    elif args.command == "render-readme":
        changed = render_readme(entries, args.readme)
        print("README.md updated." if changed else "README.md already up to date.")
        print(footer())
    elif args.command == "validate":
        print(f"OK: {len(entries)} entries valid.")
        print(footer())
    return code


if __name__ == "__main__":
    sys.exit(main())
