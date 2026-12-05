# BTC Ledger Trade Bot

[![make.fun bounty](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/qingwaUU/btc-ledger-trade-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/qingwaUU/btc-ledger-trade-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the [BTC Ledger bounty](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) on [make.fun](https://make.fun): start with 1 BTC of paper money, trade ETH, SOL and RAY against BTC on 15-minute candles, and keep the most BTC. Scored on final BTC × (1 − worst drawdown).

## Strategy

Drawdown-guarded dual-EMA trend follower — see [STRATEGY.md](STRATEGY.md):

- **Buy** only on a confirmed uptrend: fast EMA (12) above slow EMA (32), close above the fast EMA, and 12-candle momentum over 1.5%. Size is the minimum allowed, 20% of total holdings.
- **Sell in full** on trend loss (fast EMA under slow EMA), a 4% trailing stop, or a 1.5% account drawdown brake (which also blocks new entries for a 48-step cooldown).
- Keeps an exact integer ledger of its own cash, positions and pending fills, so a buy is never sized beyond the cash that can pay for it.

## Run

```sh
python3 main.py
```

The bot reads one BTC-quoted candle per line on stdin (JSON) and answers
each line with one JSON decision (`{"action":"hold"}`, `{"action":"buy","pct":N}`,
`{"action":"sell","pct":N}`), then exits at end of input. No randomness,
no clock, no network — the same candles always give the same answers.

## Local verification

Replayed on the kit's frozen practice window (2026-12-01 → 2026-12-04,
288 steps × 3 assets) with an exact integer reimplementation of the house
engine:

| | Score (BTC) | Final (BTC) | Worst drawdown | Trades |
|---|---|---|---|---|
| This bot | **1.024381** | 1.036977 | 1.21% | 9 |
| Hold | 1.000000 | 1.000000 | 0% | 0 |

Same window played backwards (falling market): score 0.9689 BTC, final
0.9843 BTC, worst drawdown 1.57%, 8 trades. Two runs over the same feed
give byte-identical answers.

## Files

- `main.py` — the bot (entrypoint)
- `STRATEGY.md` — how it decides
- `LICENSE` — MIT
