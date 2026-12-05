# Strategy: BTC Ledger — Drawdown-Guarded Dual-EMA Trend Follower

## Goal

Score = final BTC × (1 − worst drawdown). Both halves matter equally: a
bot that gains 5% but suffers a 5% drawdown scores about the same as one
that just holds. So this bot trades rarely, risks little per trade, and
exits fast when it is wrong.

## What it trades

ETH, SOL and RAY quoted in BTC, on 15-minute candles. The bot starts with
1 BTC of paper money, pays 0.3% per trade, and every trade is at least 20%
of total holdings. Orders fill at the next candle's open.

## Entries

A buy needs all three at once, per asset:

1. **Trend:** fast EMA (12 candles) above slow EMA (32 candles).
2. **Confirmation:** the close above the fast EMA.
3. **Momentum:** the close is more than 1.5% above the close 12 candles ago.

Size is the minimum allowed: 20% of total holdings. The bot keeps an exact
integer ledger of its own cash, positions and pending fills, and never sizes
a buy beyond the cash that can actually pay for it (cash minus the spend of
buys still waiting to fill). At most one position per asset; a pending buy
counts toward the book.

No new buys open in the last 24 steps (6 hours): a late entry has no time
to earn back its fee.

## Exits

A position is sold in full (sell 100%) when any of these fires:

- **Trend loss:** fast EMA falls back under slow EMA.
- **Trailing stop:** the close falls more than 4% below the position's
  highest close since entry.
- **Account drawdown brake:** total equity falls 1.5% below its peak.
  The brake sells every position and blocks new entries for a 48-step
  (12-hour) cooldown, then re-arms from the new equity level — so one dip
  cannot end the run, and a falling market cannot be re-bought over and
  over. In the practice window this brake never fires; in a reversed
  (falling) replay of the same window it is what keeps the loss small.

## Why this shape

- **Small size (20%)** keeps every drawdown small, and the score
  multiplies by (1 − drawdown), so small size pays twice.
- **Triple confirmation** (EMA cross + close above fast EMA + momentum)
  keeps the bot out of chop, where fees would bleed it.
- **Trailing stop + brake** cap the damage when a trend reverses, which is
  the only way a trend follower loses badly.

## Local verification (practice window, 2026-12-01 → 2026-12-04)

Replayed with an exact integer reimplementation of the house engine on the
kit's frozen practice candles (288 steps × 3 assets):

- Score **1.024381 BTC**, final **1.036977 BTC**, worst drawdown **1.21%**,
  **9 filled trades** (hold scores exactly 1.000000 BTC).
- Same window played backwards (a falling market): score 0.9689 BTC,
  final 0.9843 BTC, worst drawdown 1.57%, 8 trades.
- Two runs over the same feed give byte-identical answers (deterministic:
  no randomness, no clock, no network).

## Limits

The bot reads lines on stdin until EOF and answers one JSON decision per
line. It never touches the network, the clock, or the filesystem.
