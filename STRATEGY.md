# Strategy: Confirmed-Trend Follower

## Goal
Maximise `final BTC × (1 − worst drawdown)` on 15-minute candles of ETH, SOL
and RAY quoted in BTC, starting from 1 BTC. The score punishes drawdowns as
much as it rewards gains, so the bot must catch real uptrends and refuse to
bleed in flat or falling markets.

## Signals
Per asset the bot keeps the closes and compares:
- a fast SMA of 8 candles (2 hours) with a slow SMA of 32 candles (8 hours);
- the 48-candle (12-hour) momentum, `close / close[-49] − 1`.

An asset trends up when its fast SMA clears its slow SMA by 0.5%, the price
sits above the fast SMA, and 12-hour momentum is above +1%.

## Entry
It buys only when the asset trends up **and at least two of the three assets
trend up at the same time**. A lone asset's wiggle never opens a position; a
real regime (usually BTC moving against the dollar) moves all three. It buys
33% of total holdings per asset, so three trending assets put it ~99%
invested, and it never spends more BTC than it holds: it mirrors the ledger
(a buy fills at the next candle's open, an order whose asset skips the next
step is dropped) and sizes each buy against the BTC still free after pending
buys.

## Exit
It sells 100% only on a decisive break: the close 1% under the slow SMA, 6%
under the position's peak, 3% under the fast SMA (a sharp crash), or 12-hour
momentum under −2%. Small 15-minute noise never closes a position. At the end
of the window the ledger sells whatever is left at the latest close.

## Backtest (practice window, 1–4 Dec 2026)
- Practice score ≈ 1.044 BTC (final ≈ 1.065, worst drawdown ≈ 1.95%).
- The same rules on the window's first half (flat market) and on the
  time-reversed window (falling market) make no trades at all and keep
  exactly 1.000 BTC: the confirmation filter refuses false entries.
- For comparison, the kit's one-candle momentum baseline scores ≈ 0.621 on
  the same window, and buy-and-hold of one asset ≈ 1.03–1.07.
