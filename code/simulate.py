"""Runs the two setups along the price model's paths and writes data/sim_today.npz and data/sim_changed_design.npz.

This script needs the simulator, which is not in this repo, and the price model's paths, which paths.py writes:

  YB_ENGINE    path to the simulator binary: a wei-exact C++ port of the Yield Basis contracts (Twocrypto pool, fee
               policy, LevAMM, LT) with the rules of the changed design added as options
  YB_PATHS_A   the price model's one-year paths, float64 minute closes, 12 paths in one file (paths/a_12.f64)
  YB_PATHS_B   the same, 24 more paths (paths/b_24.f64)

Both setups start from the cbBTC market as it stood on chain at block 26,520,775 (29 Nov 2026 12:01 UTC, where the
model's paths start; data/cbbtc_state_block_26520775.json). Only arbitrageurs trade: one who arbitrages the pool
against the BTC price and one who re-levers the LevAMM. The traders act every minute.

Path 4 of the first file (BTC rises 4.7x on it) is left out of this data set. That leaves 35 paths.
"""
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import style as S

MINUTES = 525_601                      # one year of minute closes per path
STATE = json.loads((S.DATA / "cbbtc_state_block_26520775.json").read_text())
T0 = json.loads((S.DATA / "cbbtc_history.json").read_text())["start_of_model_paths"]     # 29 Nov 2026 12:01 UTC

# ---- today's setup: the contracts and settings as they are on chain
TODAY = {}

# ---- the changed design
CHANGED = {
    # settings of the existing contracts
    "fee_cap": 0.10,                   # the fee policy's cap on a swap fee: 2 % -> 10 % (the contract's maximum)
    "levamm_fee": 0.05,                # 1.8 % -> 5 % (the contract's maximum is 10 %)
    "base_fee": 0.006,                 # 0.30 % -> 0.60 %
    "borrow_rate": 0.0,                # 1.1 % a year -> 0: nothing has to be saved up for price_scale steps any more
    # the share of a swapper's edge against Pyth that the fee takes stays at today's 87.5 %
    # the new rules (options of the simulator)
    "rule": {
        "target": 0,                   # price_scale heads for the Pyth price itself, not for a smoothed one
        "when": 5, "k": 1.15,          # ... but only once the gap has passed 1.15 times a normal day's move
        "S2": 0.06,                    # ... or 6 %, whichever comes first
        "walk": True, "cap": 0.001,    # then it walks back, at most 0.1 % a step, until it is at the price, and parks again
        "gate": 1,                     # no check whether the pool has saved enough for the step
        "net": True, "reval": True,    # with every step the LevAMM mints (price_scale up) or repays (down) crvUSD in the
                                       # pool: the pool's BTC times the change of price_scale
        "lagf": (12 / 60) ** 0.5,      # the rule sees a price about 12 seconds old
        "fresh": True,                 # once the first catch-up is done the LT books its value as it stands: the DAO's
                                       # cut applies to every gain from there, the stakers' loss on record is dropped
        "a_after": 3.0,                # and the pool becomes three times as concentrated (A = 5 -> 15)
    },
}


def job(design, prices):
    j = json.loads(json.dumps(STATE["market"]))
    if "fee_cap" in design:
        j["policy"]["fallback_fee"] = str(int(round(design["fee_cap"] * 1e10)))
    if "base_fee" in design:
        j["policy"]["base_fee"] = str(int(round(design["base_fee"] * 1e10)))
    if "levamm_fee" in design:
        j["amm"]["fee"] = str(int(round(design["levamm_fee"] * 1e18)))
    if "borrow_rate" in design:
        j["amm"]["rate"] = str(int(design["borrow_rate"] / 31_536_000 * 1e18))
    if "rule" in design:
        j["mech"] = design["rule"]
    j.update({"path": {"t0": T0, "p": prices.tolist()}, "real_path": True, "rescale": False, "nre": 1, "trace": True, "threads": 1,
              "step_min": 1, "agg_p": STATE["crvusd_price"], "agg_pw": STATE["crvusd_price_w"]})
    return j


def run(args):
    design, prices = args
    r = subprocess.run([os.environ["YB_ENGINE"], "sim"], input=json.dumps(job(design, prices)), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    out = json.loads(r.stdout)
    x = out["trace_x"]                                   # hourly books of the market
    n = len(x["pps"])
    as_floats = lambda a: np.array([np.nan if v is None else v for v in a[:n]], dtype=np.float32)
    return {"btc": as_floats(out["trace"]["mkt"]),       # BTC price
            "pps": as_floats(x["pps"]),                  # LT pricePerShare
            "wd": as_floats(x["wd"]),                    # what LT.withdraw pays per LT share, in BTC
            "admin": as_floats(x["admin"]),              # the DAO's admin fees on the LT's books, in BTC
            "np": as_floats(x["np"])}                    # net pressure, crvUSD


def paths():
    a = np.fromfile(os.environ["YB_PATHS_A"], dtype=np.float64).reshape(12, MINUTES)
    b = np.fromfile(os.environ["YB_PATHS_B"], dtype=np.float64).reshape(24, MINUTES)
    return [a[k] for k in range(12) if k != 4] + list(b)


if __name__ == "__main__":
    P = paths()
    for design, name in ((TODAY, "sim_today.npz"), (CHANGED, "sim_changed_design.npz")):
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(run, [(design, p) for p in P]))
        n = min(len(r["pps"]) for r in results)
        np.savez_compressed(S.DATA / name, t0=T0, **{key: np.array([r[key][:n] for r in results]) for key in ("btc", "pps", "wd", "admin", "np")})
        print(name, "written:", len(results), "paths,", n, "hours each")
