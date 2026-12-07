# BTC Ledger — Confirmed-Trend Follower

Entry for the make.fun BTC Ledger bounty: a deterministic Python bot that
trades ETH, SOL and RAY quoted in BTC on 15-minute candles, starting from
1 BTC.

## Strategy

The score is final BTC times (1 − worst drawdown), so the bot must catch
real uptrends and refuse to bleed in flat or falling markets. It buys an
asset only when the asset trends up (fast 8-candle SMA above the slow
32-candle SMA by 0.5%, price above the fast SMA, 12-hour momentum above
+1%) **and** at least two of the three assets trend up at the same time.
It buys 33% of total holdings per asset, so three trending assets put it
~99% invested. It sells 100% only on a decisive break: the close 1% under
the slow SMA, 6% under the position's peak, 3% under the fast SMA, or
12-hour momentum under −2%.

See `STRATEGY.md` for the full description and backtest numbers.

## Running it

The bot reads one JSON candle per line on stdin and answers each line with
exactly one JSON decision on stdout before the next line is read:

```sh
python3 main.py < candles.ndjson
```

Decisions are `{"action":"hold"}`, `{"action":"buy","pct":N}` or
`{"action":"sell","pct":N}` with N a whole number from 20 to 100. The bot
is a pure function of the lines seen: no clock, no randomness, no network,
so the two runs of an entry always agree. Python 3.13 standard library
only.

## Practice score

On the practice window (1–4 Dec 2026) the bot scores ≈ 1.044 BTC (final
≈ 1.065, worst drawdown ≈ 1.95%, 3 trades). The same rules on the window's
first half (flat market) and on the time-reversed window (falling market)
make no trades at all and keep exactly 1.000 BTC.
