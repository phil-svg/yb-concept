"""The README's table: today's setup, concept v1 and concept v2 after one year on the 1,000 paths.

The LT holder deposits at the start; the gain is what a withdrawal pays after the year against the BTC put in. A path
on which withdrawals stop working counts as -100 % for the LT holder, and the DAO's earnings and the net pressure are
read up to that hour (the simulator's books mean nothing after it).

Reads runs/sim_today.npz, runs/sim_concept_v1.npz and runs/sim_concept_v2.npz, which simulate.py writes.
"""
import warnings

import numpy as np

import style as S
from chart import BTC_IN


def numbers(name):
    z = np.load(S.ROOT / "runs" / f"sim_{name}.npz")
    wd, admin, pps, pressure = (z[k].astype(float) for k in ("wd", "admin", "pps", "np"))
    gain, dao, trd_peak, stopped = [], [], [], 0
    for i in range(len(wd)):
        k = np.where(np.isfinite(wd[i]))[0][-1]                    # the last hour a withdrawal works
        alive = k == wd.shape[1] - 1
        stopped += not alive
        pressure[i, k + 1:] = np.nan
        gain.append((wd[i, k] / BTC_IN - 1) * 100 if alive else -100.0)
        dao.append(admin[i, k] - admin[i, 0])
        with np.errstate(all="ignore"):
            trd_peak.append(np.nanmax((1 - wd[i] / pps[i]) * 100) if alive else 100.0)
    gain, dao, trd_peak = np.array(gain), np.array(dao), np.array(trd_peak)
    days = pressure.shape[1] // 24
    with np.errstate(all="ignore"):
        day = np.nanmean(pressure[:, :days * 24].reshape(len(pressure), days, 24), 2)
        pressure_peak = np.nanmax(day[:, 7:], 1) / 1e6            # each path's highest day after the first week, $M
    return [
        ("LT holder vs HODL over the year, middle", f"{np.median(gain):+.1f} %"),
        ("LT holder vs HODL, average of the 1,000 paths", f"{gain.mean():+.1f} %"),
        ("LT holder vs HODL, 10th to 90th percentile of paths", f"{np.percentile(gain, 10):+.0f} % to {np.percentile(gain, 90):+.0f} %"),
        ("LT holder vs HODL, worst path", f"{gain.min():+.1f} %"),
        ("LT holder vs HODL, best path", f"{gain.max():+,.0f} %"),
        ("paths ending above HODL", f"{int((gain > 0).sum())} of {len(gain):,}"),
        ("paths where the LT holder loses more than half", f"{int((gain < -50).sum())}"),
        ("paths where withdrawals stop working", f"{stopped}"),
        ("DAO earnings in the year, middle", f"{np.median(dao):.1f} BTC"),
        ("DAO earnings in the year, average of the 1,000 paths", f"{dao.mean():.1f} BTC"),
        ("paths where the DAO earns under 1 BTC", f"{int((dao < 1).sum())}"),
        ("TRD, highest hour of the year (middle path / worst path)", f"{np.median(trd_peak):.0f} % / {trd_peak.max():.0f} %"),
        ("paths with TRD above 10 % at some hour", f"{int((trd_peak > 10).sum())}"),
        ("net pressure, highest day (middle path / worst path)", f"+${np.median(pressure_peak):.0f}M / +${np.nanmax(pressure_peak):.0f}M"),
    ]


if __name__ == "__main__":
    warnings.simplefilter("ignore", RuntimeWarning)
    columns = [numbers(name) for name in ("today", "concept_v1", "concept_v2")]
    print("| | today's setup | concept v1 | concept v2 |")
    print("|---|---|---|---|")
    for row in zip(*columns):
        print(f"| {row[0][0]} | " + " | ".join(value.replace("-", "\u2212") for _, value in row) + " |")
