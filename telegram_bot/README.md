# AirdropKUN Telegram bot & auto-poster

Two standard-library Python 3 scripts. No `pip install` needed.

| Script | What it does |
|---|---|
| `bot.py` | Referral / invite leaderboard bot (`/start`, `/invite`, `/leaderboard`, `/mystats`) with join verification |
| `autopost.py` | Posts verified free airdrops from `../data/airdrops.json` to the channel |

## 1. Create the bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram and send `/newbot`.
2. Pick a name and a username ending in `bot`.
3. Copy the token BotFather gives you. Keep it secret; never commit it.

## 2. Add the bot as admin

- **Channel [@airdropkunid](https://t.me/airdropkunid):** Channel settings → Administrators → Add admin → pick your bot. Give it **Post messages** (for `autopost.py`) and keep default admin rights so it receives `chat_member` updates (for join verification).
- **Community [@airdropkuncommunity](https://t.me/airdropkuncommunity):** add the bot as admin too if you want joins there to count.

## 3. Configure

```bash
cd telegram_bot
cp .env.example .env
# edit .env: TELEGRAM_BOT_TOKEN=..., TELEGRAM_CHANNEL_ID=@airdropkunid
```

Environment variables (a `.env` file in this folder is read automatically by `autopost.py`; for `bot.py` export them or use `set -a; . ./.env; set +a`):

| Variable | Used by | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | both | Token from @BotFather |
| `TELEGRAM_CHANNEL_ID` | autopost | `@airdropkunid` or the numeric `-100...` id |
| `BOT_USERNAME` | bot | Optional; auto-detected with `getMe` |
| `TRACKED_CHATS` | bot | Comma-separated chats whose joins verify referrals (default `@airdropkunid,@airdropkuncommunity`) |
| `REFERRAL_DB` | bot | SQLite file (default `referrals.db`) |

## 4. Run the auto-poster

```bash
python3 autopost.py --dry-run            # preview the next post
python3 autopost.py --dry-run --id river-s6
python3 autopost.py --dry-run --all
python3 autopost.py --id river-s6        # actually post one entry
python3 autopost.py                      # post the next unposted active entry
```

Posted ids are recorded in `.posted.json` so the same entry is not posted twice (override with `--force`). Ended entries and anything not marked `Free` are never posted.

Optional daily cron (09:00 WIB):

```cron
0 2 * * * cd /path/to/airdropkun-free-airdrops && python3 telegram_bot/autopost.py >> autopost.log 2>&1
```

## 5. Run the referral bot

```bash
set -a; . ./.env; set +a
python3 bot.py
```

The bot uses long polling, so it needs no public URL. Keep it running with `systemd`, `tmux`, or similar.

### How referral points work

1. A user sends `/invite` and gets a personal link like `https://t.me/<bot>?start=ref_<user_id>`.
2. A **new** user who opens the bot through that link is attributed to the inviter as **pending**.
3. When that user joins a tracked chat, the referral becomes **verified** (+1 point). If they leave, it stops counting; if they rejoin, it counts once again, never twice.

Anti-abuse rules: self-invites are ignored, each invitee is attributed once (first inviter wins), and users who already used the bot cannot be attributed later.

Note: Telegram only sends `chat_member` updates to bots that are admins in that chat. Without admin rights the bot still works, but referrals stay *pending*.

## Privacy

The SQLite database stores only Telegram user ids, usernames/first names, and referral/membership status. It is git-ignored. Delete `referrals.db` to erase it.
