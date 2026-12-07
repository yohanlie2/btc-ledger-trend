"""BTC Ledger bot: confirmed-trend follower for ETH, SOL and RAY quoted in BTC.

Reads one 15-minute candle per line on stdin (agent-fun/btc-ledger/v1) and
answers each line with exactly one JSON decision on stdout before the next
line is read. Pure function of the lines seen: no clock, no randomness, no
network, so the two runs of an entry always agree.

Idea
----
The score is final BTC times (1 - worst drawdown), so the bot must both
catch uptrends and refuse to bleed in flat or falling markets. It does
that with a confirmed trend filter:

* Per asset it keeps the closes and compares a fast SMA (8 candles = 2h)
  with a slow SMA (32 candles = 8h) and the 48-candle (12h) momentum.
* It buys an asset only when that asset trends up (fast SMA above the
  slow SMA by 0.5%, price above the fast SMA, 12h momentum above +1%)
  AND at least two of the three assets trend up at the same time. A lone
  asset's wiggle never opens a position; a real regime moves all three.
* It buys 33% of total holdings per asset, so three trending assets put
  it ~99% invested, and it never spends more BTC than it holds (it tracks
  pending buys and sizes each buy against the BTC still free).
* It sells 100% only on a decisive break: the close 1% under the slow
  SMA, 6% under the position's peak, 3% under the fast SMA (a sharp
  crash), or 12h momentum under -2%. Small 15-minute noise never
  closes a position.

Ledger mirror
-------------
The bot tracks its own BTC balance, positions and pending orders from the
lines, the way the ledger does: a buy decided on a line fills at the next
candle's open (so when the asset's next line arrives one step later, the
fill is applied at that line's open); an order whose asset skips the next
step is dropped. Total holdings E is the BTC balance plus every position
at its latest close, with a pending buy's BTC still counted as BTC.
"""
import json
import sys

PBTC = 10 ** 12
FEE_NUM = 9970
STEP_MS = 15 * 60_000
ASSETS = ("ETH", "SOL", "RAY")

FAST = 8          # 2h SMA
SLOW = 32         # 8h SMA
MOM_N = 48        # 12h momentum lookback
MOM_THR = 0.01    # need +1% over 12h to call it an uptrend
MARGIN = 0.005    # fast SMA must clear the slow SMA by 0.5%
BUY_PCT = 33      # percent of total holdings per asset
STOP_PEAK = 0.06  # trailing stop: 6% under the position's peak
BREAK_PCT = 0.01  # exit when the close is 1% under the slow SMA
FAST_BREAK = 0.03  # exit when the close is 3% under the fast SMA
EXIT_MOM = -0.02  # exit when 12h momentum is under -2%
CONFIRM = 2       # need this many assets trending to enter

HOLD = '{"action":"hold"}'


class Bot:
    def __init__(self):
        self.t0 = None
        self.hist = {a: [] for a in ASSETS}
        self.latest = {}
        self.btc = PBTC
        self.qty = {a: 0 for a in ASSETS}
        self.pending = {}   # asset -> (side, amount, step)
        self.entry = {}
        self.peak = {}
        self.peak_e = 0

    def equity(self):
        e = self.btc
        for a in ASSETS:
            if self.qty[a] > 0:
                e += self.qty[a] * self.latest[a] // PBTC
        return e

    def trend(self, a):
        """True when asset a trends up by the confirmed filter."""
        h = self.hist[a]
        if len(h) <= MOM_N:
            return False
        fast = sum(h[-FAST:]) / FAST
        slow = sum(h[-SLOW:]) / SLOW
        mom = h[-1] / h[-MOM_N - 1] - 1
        return fast > slow * (1 + MARGIN) and h[-1] > fast and mom > MOM_THR

    def decide(self, line):
        try:
            c = json.loads(line)
        except ValueError:
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if asset not in ASSETS or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        if self.t0 is None:
            self.t0 = t
        k = (t - self.t0) // STEP_MS
        o, cl = int(open_), int(close)
        # Resolve this asset's pending order: it filled at this line's
        # open iff this is the very next step after it was decided.
        pd = self.pending.pop(asset, None)
        if pd is not None:
            side, amt, sk = pd
            if k == sk + 1:
                if side == "buy":
                    q = (amt * FEE_NUM // 10000) * PBTC // o
                    if q > 0:
                        self.btc -= amt
                        self.qty[asset] += q
                else:
                    gross = amt * o // PBTC
                    self.btc += gross * FEE_NUM // 10000
                    self.qty[asset] -= amt
        self.latest[asset] = cl
        e = self.equity()
        if e > self.peak_e:
            self.peak_e = e
        h = self.hist[asset]
        h.append(cl)
        if len(h) < SLOW:
            return HOLD
        slow = sum(h[-SLOW:]) / SLOW
        fast = sum(h[-FAST:]) / FAST
        mom = cl / h[-MOM_N - 1] - 1 if len(h) > MOM_N else 0.0
        if self.qty[asset] > 0:
            pk = self.peak.get(asset, cl)
            if cl > pk:
                self.peak[asset] = cl
                pk = cl
            if (cl < slow * (1 - BREAK_PCT) or cl < pk * (1 - STOP_PEAK)
                    or cl < fast * (1 - FAST_BREAK) or mom < EXIT_MOM):
                q = min(e * PBTC // cl, self.qty[asset])
                if q <= 0:
                    return HOLD
                self.pending[asset] = ("sell", q, k)
                self.entry.pop(asset, None)
                self.peak.pop(asset, None)
                return '{"action":"sell","pct":100}'
            return HOLD
        n_trend = sum(1 for x in ASSETS if self.trend(x))
        if self.trend(asset) and n_trend >= CONFIRM:
            waiting = sum(v[1] for v in self.pending.values() if v[0] == "buy")
            avail = self.btc - waiting
            pct = BUY_PCT
            want = e * pct // 100
            if want > avail:
                pct = avail * 100 // e
                if pct < 20:
                    return HOLD
                want = e * pct // 100
            self.entry[asset] = cl
            self.peak[asset] = cl
            self.pending[asset] = ("buy", want, k)
            return '{"action":"buy","pct":%d}' % pct
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(bot.decide(line) + "\n")
        out.flush()


main()
