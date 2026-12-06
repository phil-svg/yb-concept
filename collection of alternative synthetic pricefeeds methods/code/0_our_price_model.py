"""Price model 0: the one we use. It is the price model of the repo's main chart (code/paths.py at the top of this
repo); this file writes the 200 one-year BTC minute paths of chart 0 (images/0_our_price_model.png).

A path is stitched together from blocks of BTC's real one-minute history (Binance BTCUSDT closes, 1 Dec 2017 to
29 Sep 2026; data/btc_minutes.npz at the top of this repo):

  - a block is 3 to 10 days long and starts and ends only at a calm minute, so a crash is never cut in two
  - the next block is drawn among the 150 calm minutes whose 7-day and 60-day volatility are closest to the path's
    own at that point: calm follows calm and wild follows wild, as in the history
  - the draw is weighted so that every stretch of the history comes up about equally often
    (data/price_model_weights.npz, worked out by calibrate() in code/paths.py)
  - the history's average minute move is taken out, so the paths have no drift

Inside a block every minute move is a real one. All paths start at BTC's price of 29 Nov 2026 12:01 UTC (Binance
BTCUSDT) and at BTC's volatility of that moment.

  python 0_our_price_model.py              paths/0_our_price_model.f64 beside the images and code folders (840 MB)

The file holds its paths one after another, 525,601 float64 minute closes each. They are the first 200 of the 1,000
paths of the main chart.
"""
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
DATA = HERE.parents[2] / "data"
OUT = HERE.parents[1] / "paths" / "0_our_price_model.f64"

YEAR = 525_600                                      # minutes
WEEK, MONTH, TWO_MONTHS = 10_080, 43_200, 86_400    # minutes
HALF = 360                                          # a minute is judged calm on the 6 hours before and after it
NEIGHBOURS = 150                                    # the next block is drawn among this many calm minutes
SHORTEST, LONGEST = 3, 10                           # a block's length in days
N_PATHS, SEED = 200, 20261118

# where every path starts: BTC's price on 29 Nov 2026 12:01 UTC (Binance BTCUSDT) and its volatility over the 7 and
# the 60 days before (log of the yearly figure: 60 % and 45 %)
START = {"price": 59048.6796875, "vol_7d": -0.5162556117775964, "vol_60d": -0.794775545676832}


def history():
    """BTC's one-minute moves (log), the average move taken out. The file holds the closes in cents as changes from
    one minute to the next; it also holds the time of the first minute and the 34 exchange outages. An outage's move
    is kept as one minute's, and a block may run across it."""
    z = np.load(DATA / "btc_minutes.npz")
    closes = np.cumsum(z["close_cents_change"].astype(np.int64)) / 100.0
    r = np.diff(np.log(closes))
    return r - r.mean()


def calm_minutes(r):
    """The minutes a block may start or end at, at most one a day, with the 7-day and 60-day volatility behind each
    and its draw weight."""
    n = len(r)
    cs = np.concatenate([[0.0], np.cumsum(r * r)])
    a = np.arange(1440, n - 30 * 1440, 60)                        # every full hour, a day in, with room ahead
    month = (cs[a] - cs[np.maximum(a - MONTH, 0)]) / np.minimum(a, MONTH)
    activity = (cs[a + HALF] - cs[a - HALF]) / (2 * HALF) / month  # the 12 hours around it against the month before
    lp = np.concatenate([[0.0], np.cumsum(r)])
    hours = lp[a[:, None] + np.arange(-HALF, HALF + 1, 60)[None, :]]
    largest = np.abs(np.diff(hours, axis=1)).max(1) / np.sqrt(month * 60)   # largest hourly move, in the month's hourly sigmas
    cut = a[(activity < 1.0) & (largest < 3.0)]
    cut = cut[np.unique(cut // 1440, return_index=True)[1]]       # one a day: neighbouring hours look alike
    v7, v60 = (np.log(np.sqrt((cs[cut] - cs[np.maximum(cut - W, 0)]) / np.minimum(cut, W) * YEAR)) for W in (WEEK, TWO_MONTHS))
    z = np.load(DATA / "price_model_weights.npz")
    assert np.array_equal(z["cut"], cut), "the weights file belongs to another history"
    return {"cut": cut, "v7": v7, "v60": v60, "w": z["w"]}


def path(r, calm, minutes, vol, rng):
    """One path of one-minute moves (log). vol: the 7-day and 60-day volatility at the start (log of the yearly
    figure)."""
    cut = calm["cut"]
    out, have, v = [], 0, vol
    while have < minutes:
        distance = np.abs(calm["v7"] - v[0]) + np.abs(calm["v60"] - v[1])
        near = np.argpartition(distance, NEIGHBOURS)[:NEIGHBOURS]
        weight = calm["w"][near]
        a = cut[near[rng.choice(NEIGHBOURS, p=weight / weight.sum())]]
        end = a + rng.integers(SHORTEST, LONGEST + 1) * 1440
        if end > cut[-1]:
            continue                                              # past the end of the history: draw again
        e = cut[np.searchsorted(cut, end)]                        # the block ends at the next calm minute
        out.append(r[a:e])
        have += e - a
        so_far = np.concatenate(out)
        v = tuple(float(np.log(np.sqrt((tail * tail).mean() * YEAR))) if len(tail) >= W else v[k]
                  for k, (W, tail) in enumerate(((WEEK, so_far[-WEEK:]), (TWO_MONTHS, so_far[-TWO_MONTHS:]))))
    return np.concatenate(out)[:minutes]


def write(out, n_paths, seed, r, calm):
    """n_paths one-year paths as minute closes, from one random stream drawn in order: path k of a file is the same
    path however many follow it."""
    rng = np.random.default_rng(seed)
    row = np.empty(YEAR + 1, np.float64)
    with open(out, "wb") as f:
        for _ in range(n_paths):
            moves = path(r, calm, YEAR, (START["vol_7d"], START["vol_60d"]), rng)
            row[0] = 0.0
            np.cumsum(moves, out=row[1:])
            np.exp(row, out=row)
            row *= START["price"]
            row.tofile(f)
    print(out.name, "written:", n_paths, "paths")


if __name__ == "__main__":
    r = history()
    OUT.parent.mkdir(exist_ok=True)
    write(OUT, N_PATHS, SEED, r, calm_minutes(r))
