# btc-race-4h-20261201-1000

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/glodut815/btc-race-4h-20261201-1000/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/glodut815/btc-race-4h-20261201-1000/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

Entry for [BTC scalp race on 1-minute bars](https://make.fun/bounty/btc-race-4h-20261201-1000) on make.fun.

## Strategy

Laddered entry + capped slice rotation (Python 3.13, stdlib only, `main.py`):

- **Entry:** buy $100 of cbBTC on each of the first 10 tradable bars, until the
  full $1,000 is invested. Small slices keep the ladder's own price impact
  near zero.
- **Rotation:** once invested, every 15 bars sell a $110 slice of the position,
  then buy $100 back 8 bars later. At most 9 pairs. A pair sells a slice
  that has usually appreciated a little and re-buys slightly cheaper after a
  short pullback; when the trend is up it mostly just rides along at ~93%
  exposure.
- **No crash stop:** on the dev window a trailing stop turned a +$22 win into
  a loss, so the bot rides drawdowns instead (max drawdown stays ~3%).

Why this shape: a full round trip costs ~26 bps in fees, slippage and impact,
so frequent scalping bleeds money — every high-frequency variant tested lost
on the dev window. The edge is staying invested while BTC trends, plus a
rotation that keeps the trade count above the 20-trade guardrail on any
4-hour window.

## Local verification (exact-integer replay of the dev window)

- Dev window (1,440 bars): **net PnL +$22.42, 28 trades, 0 rejected,
  max drawdown 3.01%**
- Eleven 240-bar slices: mean PnL +$1.24, win 6/11, **28 trades in every
  slice**, max drawdown ≤ 2.17%
- Deterministic: two runs byte-identical.
