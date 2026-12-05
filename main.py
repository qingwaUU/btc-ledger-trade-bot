#!/usr/bin/env python3
"""BTC Ledger bot: drawdown-guarded dual-EMA trend follower.

Reads one BTC-quoted 15-minute candle per line on stdin (JSON:
{"asset","t","open","high","low","close","volume"}) and answers each line
with one JSON decision: {"action":"hold"} or {"action":"buy"/"sell","pct":N}.

Strategy, in one paragraph: trade only confirmed uptrends in ETH, SOL and
RAY quoted in BTC. A buy needs the fast EMA above the slow EMA, the close
above the fast EMA, and a 12-candle momentum over 1.5%; it risks the minimum
allowed share of total holdings (20%), holding any mix of the three assets
at once (a pending buy counts toward the book, so one step can never open
more positions than the universe holds). A position is sold in full when the fast EMA falls back under the slow EMA,
when the close trails more than 4% below the position's peak close, or when
the account's own equity has drawn down 1.5% from its peak — the drawdown
brake, which also blocks new entries for a 48-step cooldown and then re-arms
from the new equity level, so one dip cannot end the run and a falling
market cannot be re-bought over and over. No new buys open in the last 24
steps. The bot keeps an exact integer ledger of its own cash, positions and
pending fills (fills happen at the next candle's open, fee 0.3%), so a buy
is never sized beyond the cash that can actually pay for it. No randomness,
no clock, no network: the same candles always give the same answers.

Entrypoint: python3 main.py (run by the harness as `python3 -P -s main.py`).
"""
import json
import sys

STEP_MS = 15 * 60 * 1000
TOTAL_STEPS = 288  # the window the rules fix: 288 fifteen-minute steps
PBTC = 10 ** 12
AFTER_FEE_NUM = 9970
AFTER_FEE_DEN = 10000


def after_fee(x):
    return x * AFTER_FEE_NUM // AFTER_FEE_DEN


def value(qty, price):
    return qty * price // PBTC


class Bot:
    """Drawdown-guarded trend bot. Params are the strategy's constants."""

    def __init__(self, fast=12, slow=32, mom_n=12, mom_min=0.015,
                 entry_pct=20, trail_pct=0.04, max_pos=3, brake_dd=0.015,
                 brake_cooldown=48, no_buy_last=24, exit_last=0):
        self.fast = fast
        self.slow = slow
        self.mom_n = mom_n
        self.mom_min = mom_min
        self.entry_pct = entry_pct
        self.trail_pct = trail_pct
        self.max_pos = max_pos
        self.brake_dd = brake_dd
        self.brake_cooldown = brake_cooldown
        self.no_buy_last = no_buy_last
        self.exit_last = exit_last
        self.cash = 10 ** 12  # pBTC; starts at 1 BTC
        self.qty = {}  # asset -> quantity in 1e-12 units
        self.latest = {}  # asset -> latest close (pBTC per unit)
        self.closes = {}  # asset -> list of closes (floats, for signals)
        self.ema_fast = {}
        self.ema_slow = {}
        self.pending_buy = {}  # asset -> spend in pBTC waiting to fill
        self.pending_sell = {}  # asset -> qty waiting to fill
        self.pending_t = {}  # asset -> t the pending order was decided at
        self.peak_close = {}  # asset -> highest close since entry
        self.equity_peak = 10 ** 12
        self.braked = False
        self.brake_until_step = -1
        self.step_index = -1
        self.last_t = None

    # -- ledger ---------------------------------------------------------
    def equity(self):
        e = self.cash
        for asset, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[asset])
        return e

    def _drop_stale_pending(self, t):
        """A pending order fills at the very next step; if two steps have
        passed without its asset's line, the engine rejected it (no candle)."""
        for asset in list(self.pending_t):
            if self.pending_t[asset] + 2 * STEP_MS <= t:
                self.pending_buy.pop(asset, None)
                self.pending_sell.pop(asset, None)
                self.pending_t.pop(asset, None)

    def _apply_fill(self, asset, open_price):
        """Apply this asset's pending fill at the open of its new candle."""
        if asset in self.pending_buy:
            spend = self.pending_buy.pop(asset)
            q = after_fee(spend) * PBTC // open_price
            if q > 0:
                self.cash -= spend
                self.qty[asset] = self.qty.get(asset, 0) + q
                self.peak_close[asset] = self.latest.get(asset, open_price)
            self.pending_t.pop(asset, None)
        elif asset in self.pending_sell:
            q = self.pending_sell.pop(asset)
            gross = value(q, open_price)
            self.cash += after_fee(gross)
            self.qty[asset] = self.qty.get(asset, 0) - q
            if self.qty.get(asset, 0) <= 0:
                self.qty.pop(asset, None)
                self.peak_close.pop(asset, None)
            self.pending_t.pop(asset, None)

    # -- signals --------------------------------------------------------
    def _ema(self, prev, price, n):
        alpha = 2.0 / (n + 1.0)
        return price * alpha + prev * (1.0 - alpha) if prev is not None else price

    # -- decision -------------------------------------------------------
    def decide(self, cd):
        try:
            return self._decide(cd)
        except Exception:
            return '{"action":"hold"}'

    def _decide(self, cd):
        asset = cd["asset"]
        close = int(cd["close"])
        open_price = int(cd["open"])
        t = int(cd["t"])
        if self.last_t is None or t > self.last_t:
            self.step_index += 1
            self.last_t = t
        self._drop_stale_pending(t)
        self._apply_fill(asset, open_price)
        self.latest[asset] = close
        hist = self.closes.setdefault(asset, [])
        hist.append(float(close))
        self.ema_fast[asset] = self._ema(self.ema_fast.get(asset), float(close), self.fast)
        self.ema_slow[asset] = self._ema(self.ema_slow.get(asset), float(close), self.slow)

        steps_left = TOTAL_STEPS - 1 - self.step_index
        holding = self.qty.get(asset, 0) > 0
        if holding and close > self.peak_close.get(asset, close):
            self.peak_close[asset] = close

        equity = self.equity()
        if equity > self.equity_peak:
            self.equity_peak = equity
        if self.braked and self.step_index >= self.brake_until_step:
            # Cooldown over: re-arm from today's equity, so the brake can
            # fire again on a fresh dip instead of re-firing at once on the
            # old peak the exit already banked.
            self.braked = False
            self.equity_peak = equity
        if not self.braked and equity < self.equity_peak * (1.0 - self.brake_dd):
            self.braked = True
            self.brake_until_step = self.step_index + self.brake_cooldown

        # Exits first: a held position leaves on trend loss, trailing stop,
        # account drawdown brake, or the end-of-window wind-down.
        if holding:
            if (self.ema_fast[asset] < self.ema_slow[asset]
                    or close <= self.peak_close[asset] * (1.0 - self.trail_pct)
                    or self.braked
                    or steps_left <= self.exit_last):
                if asset not in self.pending_sell and asset not in self.pending_buy:
                    self.pending_sell[asset] = self.qty[asset]
                    self.pending_t[asset] = t
                    return '{"action":"sell","pct":100}'
            return '{"action":"hold"}'

        # Entries: confirmed uptrend only, with room in cash and in the book.
        # Pending buys count as positions: they fill at the next open, so
        # three buys decided inside one step would otherwise open three
        # positions at once despite the cap.
        if self.braked or steps_left <= self.no_buy_last:
            return '{"action":"hold"}'
        if len(self.qty) + len(self.pending_buy) >= self.max_pos:
            return '{"action":"hold"}'
        if len(hist) <= self.slow:
            return '{"action":"hold"}'
        if asset in self.pending_buy or asset in self.pending_sell:
            return '{"action":"hold"}'
        momentum = hist[-1] / hist[-1 - self.mom_n] - 1.0
        if not (self.ema_fast[asset] > self.ema_slow[asset]
                and float(close) > self.ema_fast[asset]
                and momentum > self.mom_min):
            return '{"action":"hold"}'
        waiting_buys = sum(self.pending_buy.values())
        affordable_pct = (self.cash - waiting_buys) * 100 // equity if equity > 0 else 0
        pct = min(self.entry_pct, affordable_pct)
        if pct < 20:
            return '{"action":"hold"}'
        self.pending_buy[asset] = equity * pct // 100
        self.pending_t[asset] = t
        return '{"action":"buy","pct":%d}' % pct


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        try:
            cd = json.loads(line)
            answer = bot.decide(cd)
        except Exception:
            answer = '{"action":"hold"}'
        out.write(answer + "\n")
        out.flush()


if __name__ == "__main__":
    main()
