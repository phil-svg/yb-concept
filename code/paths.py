"""The price model: writes the one-year BTC minute paths the simulation runs along.

A path is stitched together from blocks of BTC's real one-minute history (Binance BTCUSDT closes, 1 Dec 2017 to
29 Sep 2026; data/btc_minutes.npz):

  - a block is 3 to 10 days long and starts and ends only at a calm minute, so a crash is never cut in two
  - the next block is drawn among the 150 calm minutes whose 7-day and 60-day volatility are closest to the path's
    own at that point: calm follows calm and wild follows wild, as in the history
  - the draw is weighted so that every stretch of the history comes up about equally often
    (data/price_model_weights.npz, written by calibrate())
  - the history's average minute move is taken out, so the paths have no drift

Inside a block every minute move is a real one. All paths start at BTC's price of 29 Nov 2026 12:01 UTC (Binance
BTCUSDT) and at BTC's volatility of that moment.

  python paths.py                          the file simulate.py reads: paths/paths_1000.f64, 1,000 paths (4.2 GB)
  python paths.py 200 20261118 out.f64     any number of paths from any seed, here 200 from seed 20261118
  python paths.py calibrate                works out the draw weights again (about two minutes)

A file holds its paths one after another, 525,601 float64 minute closes each (4.2 MB a path). The paths come from one
random stream drawn in order, so the first 200 of the 1,000 are the 200 that the second command writes.
"""
import sys

import numpy as np

import style as S

YEAR = 525_600                                      # minutes
WEEK, MONTH, TWO_MONTHS = 10_080, 43_200, 86_400    # minutes
HALF = 360                                          # a minute is judged calm on the 6 hours before and after it
NEIGHBOURS = 150                                    # the next block is drawn among this many calm minutes
SHORTEST, LONGEST = 3, 10                           # a block's length in days
WEIGHTS = S.DATA / "price_model_weights.npz"

# where every path starts: BTC's price on 29 Nov 2026 12:01 UTC (Binance BTCUSDT) and its volatility over the 7 and
# the 60 days before (log of the yearly figure: 60 % and 45 %)
START = {"price": 59048.6796875, "vol_7d": -0.5162556117775964, "vol_60d": -0.794775545676832}

# the file simulate.py reads: its name, the number of paths and the seed
FILE, N_PATHS, SEED = "paths_1000.f64", 1000, 20261118


def history():
    """BTC's one-minute moves (log), the average move taken out. The file holds the closes in cents as changes from
    one minute to the next; it also holds the time of the first minute and the 34 exchange outages. An outage's move
    is kept as one minute's, and a block may run across it."""
    z = np.load(S.DATA / "btc_minutes.npz")
    closes = np.cumsum(z["close_cents_change"].astype(np.int64)) / 100.0
    r = np.diff(np.log(closes))
    return r - r.mean()


def calm_minutes(r, calibrated=True):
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
    # before calibration a calm minute weighs as much as the history it stands for, counted BACK to the calm minute
    # before it. Counted forward the weight would pick crashes on purpose: the gap after a calm minute is long
    # exactly when a wild stretch follows.
    w = np.diff(np.concatenate([[cut[0] - 60], cut])).astype(float)
    if calibrated and WEIGHTS.exists():
        z = np.load(WEIGHTS)
        if np.array_equal(z["cut"], cut):
            w = z["w"]
    return {"cut": cut, "v7": v7, "v60": v60, "w": w}


def path(r, calm, minutes, vol, rng, blocks=None):
    """One path of one-minute moves (log). vol: the 7-day and 60-day volatility at the start (log of the yearly
    figure). blocks: a list that receives each block's start and end in the history."""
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
        if blocks is not None:
            blocks.append((a, e))
        so_far = np.concatenate(out)
        v = tuple(float(np.log(np.sqrt((tail * tail).mean() * YEAR))) if len(tail) >= W else v[k]
                  for k, (W, tail) in enumerate(((WEEK, so_far[-WEEK:]), (TWO_MONTHS, so_far[-TWO_MONTHS:]))))
    return np.concatenate(out)[:minutes]


def coverage(r, calm, n_paths, seed):
    """How often each minute of the history lands in a path, over n_paths two-year paths that start at calm minutes
    drawn by their weights."""
    n = len(r)
    count = np.zeros(n + 1, np.int64)
    rng = np.random.default_rng(seed)
    for _ in range(n_paths):
        c = rng.choice(len(calm["cut"]), p=calm["w"] / calm["w"].sum())
        blocks = []
        path(r, calm, 2 * YEAR, (calm["v7"][c], calm["v60"][c]), rng, blocks=blocks)
        for a, e in blocks:
            count[a] += 1
            count[e] -= 1
    return np.cumsum(count)[:n]


def calibrate(r, rounds=4, n_paths=600, seed=100, eta=0.8):
    """The draw weights that make every stretch of the history come up about equally often. Without them the paths
    drift to middling volatility and the wildest weeks are drawn too rarely. Each round runs n_paths paths, measures
    how often the week after each calm minute was drawn, and scales that minute's weight by
    (average / that) ** eta, between a quarter and four times. Writes data/price_model_weights.npz."""
    calm = calm_minutes(r, calibrated=False)
    cut = calm["cut"]
    for k in range(rounds):
        drawn = coverage(r, calm, n_paths, seed + k)
        average = drawn.mean()
        total = np.concatenate([[0], np.cumsum(drawn)])
        end = np.minimum(cut + WEEK, len(drawn))
        week_after = (total[end] - total[cut]) / (end - cut)
        calm["w"] = calm["w"] * np.clip((average / np.maximum(week_after, 1e-9)) ** eta, 0.25, 4.0)
        print(f"round {k + 1}: the week after a calm minute is drawn, against the average, 5 % / middle / 95 % = "
              f"{np.quantile(week_after / average, [0.05, 0.5, 0.95]).round(2)}", flush=True)
    np.savez(WEIGHTS, cut=cut, w=calm["w"])
    return calm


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
    print(out, "written:", n_paths, "paths")


if __name__ == "__main__":
    r = history()
    if sys.argv[1:] == ["calibrate"]:
        calibrate(r)
    elif len(sys.argv) == 4:
        write(sys.argv[3], int(sys.argv[1]), int(sys.argv[2]), r, calm_minutes(r))
    else:
        (S.ROOT / "paths").mkdir(exist_ok=True)
        write(S.ROOT / "paths" / FILE, N_PATHS, SEED, r, calm_minutes(r))
