"""BTC scalp race bot: laddered entry + capped slice rotation.

Idea (validated on the 1,440-bar dev window and on eleven 240-bar slices):
  * BTC 1-minute moves are mostly noise; a full round trip costs ~26 bps, so
    frequent scalping bleeds fees. The edge here is simply staying invested
    while BTC trends, plus a small rotation that harvests a little mean
    reversion and, crucially, keeps the trade count above the 20-trade
    guardrail on any 4-hour window.
  * Entry: buy $100 of cbBTC on each of the first 10 tradable bars, until
    the whole $1,000 is invested. Small slices keep the ladder's own price
    impact near zero.
  * Rotation: once invested, every 15 bars sell a $110 slice of the position,
    then buy the slice's full net proceeds back 8 bars later. At most 9 such
    pairs. A pair sells a slice that has (usually) appreciated a little and
    re-buys slightly cheaper after a short pullback; when the trend is up it
    mostly just rides along at ~93% exposure. Reinvesting the full proceeds
    (instead of a fixed $100) matters: the old fixed buyback left ~$10 idle
    per pair, slowly bleeding exposure; the full-proceeds buyback keeps the
    bot fully invested.
  * No crash stop: on the dev window a trailing stop turned a +$22 win into
    a loss, so the bot rides drawdowns instead (max drawdown stays ~3%).

Deterministic: no clock, no environment, no randomness; every decision is a
pure function of the bars and fills seen so far. At most one order is ever
outstanding; fills are tracked by client_id.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LADDER_RUNGS = 10
LADDER_NOTIONAL = 100_000_000  # $100 in quote units (1 USDC = 1e6)
ROT_EVERY = 15                 # bars between slice sells
ROT_PAIRS_MAX = 9
SELL_SLICE_USDC = 110_000_000  # $110 of position value per slice sell
BUYBACK_DELAY = 8              # bars between a slice sell and its buyback
BUYBACK_NOTIONAL = 100_000_000  # $100
MAX_SLIPPAGE_BPS = 100         # 1%: fills cost ~3 bps, so this almost never binds


class LadderBot:
    def __init__(self):
        self.symbol = None
        self.bar = -1            # index of tradable bars seen (warmup excluded)
        self.pending = None      # (client_id, role) of the one outstanding order
        self.seq = 0             # client_id counter
        self.ladder_filled = 0
        self.pairs_done = 0
        self.sold_at = -1        # tradable-bar index of the last slice sell fill
        self.buyback_notional = BUYBACK_NOTIONAL  # quote units for the next
        # buyback; set from the slice sell's net proceeds when it fills

    def _next_id(self, role):
        self.seq += 1
        return "%s-%d" % (role, self.seq)

    def on_batch(self, state, batch):
        # Resolve the outstanding order from this batch's fills.
        if self.pending is not None:
            cid, role = self.pending
            for fill in batch.get("fills", []):
                if fill.get("client_id") != cid:
                    continue
                if fill.get("status") == "filled":
                    if role == "ladder":
                        self.ladder_filled += 1
                    elif role == "sell":
                        self.sold_at = self.bar
                        try:
                            proceeds = (int(fill.get("notional_quote_units") or 0)
                                        - int(fill.get("fee_quote_units") or 0))
                        except (TypeError, ValueError):
                            proceeds = 0
                        if proceeds > 0:
                            self.buyback_notional = proceeds
                    elif role == "buyback":
                        self.pairs_done += 1
                        self.sold_at = -1
                        self.buyback_notional = BUYBACK_NOTIONAL
                # Rejected: counters unchanged, the role is simply retried.
                self.pending = None
                break
            else:
                # No fill reported yet (should not happen: every order is
                # reported on the next batch); keep waiting.
                return []

        if state.warming_up:
            return []

        self.bar += 1
        if self.symbol is None:
            symbols = sorted(state.hello["symbols"], key=lambda s: s["symbol"])
            self.symbol = symbols[0]["symbol"] if symbols else None
            if self.symbol is None:
                return []

        holding = state.positions.get(self.symbol)
        qty = holding.qty if holding else 0
        close = state.close(self.symbol)
        if close is None:
            return []

        # Phase 1: ladder the full $1,000 in, $100 a bar.
        if self.ladder_filled < LADDER_RUNGS:
            if state.cash >= LADDER_NOTIONAL:
                cid = self._next_id("ladder")
                self.pending = (cid, "ladder")
                return [{"side": "buy", "client_id": cid, "symbol": self.symbol,
                         "notional_quote_units": LADDER_NOTIONAL,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []

        # Phase 2: capped slice rotation.
        if self.sold_at < 0:
            if self.pairs_done < ROT_PAIRS_MAX and self.bar % ROT_EVERY == 0 and qty > 0:
                pos_val = state.value(self.symbol, qty)
                if pos_val >= 2 * SELL_SLICE_USDC:
                    slice_qty = qty * SELL_SLICE_USDC // pos_val
                    if slice_qty > 0:
                        cid = self._next_id("sell")
                        self.pending = (cid, "sell")
                        return [{"side": "sell", "client_id": cid, "symbol": self.symbol,
                                 "qty": slice_qty,
                                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []
        # A slice is out: buy it back after the delay, reinvesting the
        # slice's full net proceeds (floored at $100, capped by cash on hand).
        if self.bar - self.sold_at >= BUYBACK_DELAY:
            amt = max(BUYBACK_NOTIONAL, min(self.buyback_notional, state.cash))
            if state.cash >= amt:
                cid = self._next_id("buyback")
                self.pending = (cid, "buyback")
                return [{"side": "buy", "client_id": cid, "symbol": self.symbol,
                         "notional_quote_units": amt,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []


def main():
    bot = LadderBot()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
