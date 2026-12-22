# 🪂 AirdropKUN Free Airdrops: Verified Free Airdrop Tracker & Telegram Bot

[![Daily tracker update](https://github.com/ariaerendev/airdropkun-free-airdrops/actions/workflows/update-tracker.yml/badge.svg)](https://github.com/ariaerendev/airdropkun-free-airdrops/actions/workflows/update-tracker.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Telegram Channel](https://img.shields.io/badge/Telegram-@airdropkunid-26A5E4?logo=telegram&logoColor=white)](https://t.me/airdropkunid)

**Verified, FREE crypto airdrops only.** Claim deadlines, free campaigns and free testnets, checked by [AirdropKUN](https://t.me/airdropkunid) and scored by risk: 🟢 low · 🟡 medium. No pay-to-join, no deposits, no "claim fees".

**Hanya airdrop GRATIS yang terverifikasi.** Deadline klaim, campaign gratis, dan testnet gratis, dicek oleh AirdropKUN dan diberi skor risiko. Tanpa bayar untuk ikut, tanpa deposit, tanpa "biaya klaim".

> 📢 **Daily verified free airdrops / Airdrop gratis terverifikasi tiap hari:** [t.me/airdropkunid](https://t.me/airdropkunid)
> 💬 **Community / Komunitas:** [t.me/airdropkuncommunity](https://t.me/airdropkuncommunity)

---

## 📅 Live verified free airdrops & claim deadlines

<!-- AIRDROP_TABLE_START -->
| | Project | Type | Deadline (UTC) | Time left | Cost | Link |
|---|---|---|---|---|---|---|
| 🟢 | River Rivermas Challenge | campaign | Dec 25, 2026 (time TBA) | 3d 7h | Free | [official](https://x.com/RiverdotInc) |
| 🟡 | Ondo Perps Season 1 rewards claim | claim | Dec 28, 2026 13:30 | 6d 4h | Free | [official](https://ondo.foundation) |
| 🟡 | StandX $DUSD airdrop claim | claim | Dec 31, 2026 08:00 | 8d 22h | Free | [official](https://standx.com/airdrop) |
| 🟢 | River S6 Airdrop (River Pts) | claim | Dec 31, 2026 (time TBA) | 9d 7h | Free | [official](https://app.riverai.inc/airdrop) |
| 🟢 | Extended $XTEN: sign terms & delegate stake | claim | Dec 31, 2026 23:59 | 9d 14h | Free | [official](https://extended.exchange) |
| 🟢 | Katana $KAT legacy rewards claim | claim | Dec 31, 2026 23:59 | 9d 14h | Free | [official](https://app.katana.network) |
| 🟢 | Nillion Secret Santa ($NIL draw) | campaign | Jan 05, 2027 (time TBA) | 14d 7h | Free | [official](https://christmas.nillion.com) |
| 🟢 | Jupiter Q3 ASR claim | claim | Jan 12, 2027 (time TBA) | 21d 7h | Free | [official](https://vote.jup.ag/asr) |
| 🟢 | Grass Stage 2 USDC rewards claim | claim | Jan 22, 2027 (time TBA) | 31d 7h | Free | [official](https://app.grass.io) |
| 🟡 | GenLayer $GEN airdrop (check only) | claim | No fixed deadline | — | Free | [official](https://airdrop.genlayer.com) |
| 🟢 | Elyon Chain Testnet | testnet | No fixed deadline | ongoing | Free | [official](https://testnet.elyon.network) |
| 🟢 | Sei Giga Testnet | testnet | No fixed deadline | ongoing | Free | [official](https://faucet.giga-testnet-1.platform.sei.io) |
| 🟢 | Push Chain Donut Testnet | testnet | No fixed deadline | ongoing | Free | [official](https://portal.push.org) |
| 🟢 | Quip Network Points | testnet | No fixed deadline | ongoing | Free | [official](https://app.quip.network/points) |

_Table auto-generated from [`data/airdrops.json`](data/airdrops.json). Countdown as of 2026-12-22 09:14 UTC. 🟢 low risk · 🟡 medium risk · ⏰ closes within 72h._
<!-- AIRDROP_TABLE_END -->

Data lives in [`data/airdrops.json`](data/airdrops.json). A GitHub Action refreshes the countdown every day at 01:00 UTC (08:00 WIB). Deadlines marked "time TBA" had no announced closing time and are counted to the end of that day (WIB). Always double-check on the official site before acting.

---

## 🧰 Tracker CLI (zero dependencies)

Requires Python 3.9+ and nothing else.

```bash
git clone https://github.com/ariaerendev/airdropkun-free-airdrops.git
cd airdropkun-free-airdrops

python3 airdrop_tracker.py list                      # all verified free airdrops
python3 airdrop_tracker.py list --category claim     # claim | campaign | testnet
python3 airdrop_tracker.py list --risk yellow        # green | yellow
python3 airdrop_tracker.py list --lang id            # Indonesian notes
python3 airdrop_tracker.py deadlines                 # countdown, ⏰ marks <72h
python3 airdrop_tracker.py check-rpc                 # read-only testnet RPC health
python3 airdrop_tracker.py render-readme             # refresh the table above
python3 airdrop_tracker.py validate                  # validate data/airdrops.json
```

`check-rpc` only calls the read-only `eth_blockNumber` JSON-RPC method on public testnet endpoints (Elyon Chain, Sei Giga, Push Chain Donut). It never touches a wallet.

## 🤖 Telegram referral bot & channel auto-poster

The [`telegram_bot/`](telegram_bot/) folder has two small scripts that use only the Python standard library (`urllib` + `sqlite3`):

- **`bot.py`**: invite leaderboard bot. `/start` (with `ref_<user_id>` invite links), `/invite`, `/leaderboard`, `/mystats`. A referral counts as verified only when the invited user actually joins [@airdropkunid](https://t.me/airdropkunid) or [@airdropkuncommunity](https://t.me/airdropkuncommunity) (via `chat_member` updates). Self-invites, repeat joins and re-attribution are ignored.
- **`autopost.py`**: formats entries from `data/airdrops.json` into the AirdropKUN post style (KUN Verified ✅, risk badge, free-only warning, official link, EN + 🇮🇩 line) and posts to the channel. Supports `--dry-run`, `--id` and `--all`.

```bash
python3 telegram_bot/autopost.py --dry-run --all      # preview posts, send nothing
```

Setup instructions: [telegram_bot/README.md](telegram_bot/README.md).

**No spam, by design:** this repo contains no member adders, no user scrapers and no mass-DM tools. The bot only replies to people who message it, and posts only to a channel where it was added as admin.

## 🛡️ Safety & anti-scam rules

- ✅ Free only. If a "claim" asks you to pay a fee, deposit, or buy something, it is not a free airdrop.
- 🔐 Never share your seed phrase or private key with anyone, including admins.
- ✍️ Never sign token approvals or permits to claim an airdrop.
- 🔗 Use only the official links listed here or posted on [t.me/airdropkunid](https://t.me/airdropkunid).
- 👛 Use a separate wallet for testnets and new dApps.
- 🎁 Rewards are never guaranteed; testnets may never launch a token.

🇮🇩 **Aturan aman:** gratis saja; jangan pernah bagikan seed phrase atau private key; jangan tanda tangan approval/permit untuk klaim; pakai link resmi saja; pakai wallet terpisah untuk testnet.

## 🤝 Contributing

Found a wrong deadline or a free airdrop we missed? Open an issue or pull request with an official source link. Paid or pay-to-join offers will not be added. You can also discuss it in the [community](https://t.me/airdropkuncommunity).

## 🧪 Tests

```bash
python3 -m unittest discover -s tests -v
```

## 📄 License

[MIT](LICENSE). Not financial advice. DYOR.

### Enabling the daily GitHub Action

The workflow is stored in [`ci/update-tracker.yml`](ci/update-tracker.yml). To turn it on, copy it to `.github/workflows/update-tracker.yml` (via the GitHub web editor: Add file → Create new file) and commit. It runs the tests, refreshes the table above daily at 01:00 UTC (08:00 WIB), and can be started manually from the Actions tab.
