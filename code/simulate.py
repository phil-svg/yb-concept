"""Runs today's setup, concept v1 and concept v2 along the price model's 1,000 paths and writes runs/sim_today.npz,
runs/sim_concept_v1.npz and runs/sim_concept_v2.npz (about 320 MB together; not in this repo).

This script needs the simulator, which is not in this repo, and the price model's paths, which paths.py writes:

  YB_ENGINE    path to the simulator binary: a wei-exact C++ port of the Yield Basis contracts (Twocrypto pool, fee
               policy, LevAMM, LT) with the rules of the changed design added as options
  YB_PATHS     the price model's 1,000 one-year paths, float64 minute closes (default: paths/paths_1000.f64)

All three setups start from the same fresh market (data/fresh_market_50m.json, built by fresh_market.py): a cbBTC pool
of $50M at perfect balance at the BTC price the paths start from, with every setting as on chain at block 26,520,775.
Only arbitrageurs trade: one who arbitrages the pool against the BTC price and one who re-levers the LevAMM. The
traders act every minute. There are no ordinary swappers and no liquidators.

3,000 runs take about 17 minutes on 8 processes. Every run is saved as it finishes (runs/parts/), so a stopped run
picks up where it was.
"""
import copy
import json
import multiprocessing
import os
import subprocess

import numpy as np

import style as S

MINUTES = 525_601                      # one year of minute closes per path
HOURS = 8_761                          # the simulator's books, one row an hour
STATE = json.loads((S.DATA / "fresh_market_50m.json").read_text())
T0 = 1795953695                        # 29 Nov 2026 12:01 UTC, where the model's paths start
RUNS = S.ROOT / "runs"

# ---- today's setup: the contracts and settings as they are on chain
TODAY = {}

# ---- concept v1
CONCEPT_V1 = {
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
        "arm_gap": 0.005,              # all of it comes on once price_scale is within 0.5 % of the price: in a fresh
        "arm_all": True,               # market that is the first minute
        "fresh": True,                 # at that moment the LT books its value as it stands (a fresh market has no
                                       # loss on record), and the DAO's cut applies to every gain from there
        "a_after": 3.0,                # and the pool becomes three times as concentrated (A = 5 -> 15)
    },
}

# ---- concept v2: concept v1 with a tighter stop
CONCEPT_V2 = copy.deepcopy(CONCEPT_V1)
CONCEPT_V2["rule"]["k"] = 0.4          # price_scale starts walking once the gap has passed 0.4 of a normal day's move

SETUPS = {"today": TODAY, "concept_v1": CONCEPT_V1, "concept_v2": CONCEPT_V2}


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
              "step_min": 1, "agg_p": STATE["crvusd_price"], "agg_pw": STATE["crvusd_price_w"],
              "cap_alloc": True})      # the LevAMM cannot lend more crvUSD than it was allocated ($100M)
    return j


def run(design, prices):
    r = subprocess.run([os.environ["YB_ENGINE"], "sim"], input=json.dumps(job(design, prices)), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-300:])
    out = json.loads(r.stdout)
    x = out["trace_x"]                                   # hourly books of the market
    n = len(x["pps"])
    n = min(n, HOURS)
    as_floats = lambda a: np.array([np.nan if v is None else v for v in a[:n]] + [np.nan] * (HOURS - n), dtype=np.float32)
    return {"btc": as_floats(out["trace"]["mkt"]),       # BTC price
            "pps": as_floats(x["pps"]),                  # LT pricePerShare
            "wd": as_floats(x["wd"]),                    # what LT.withdraw pays per LT share, in BTC (none where it reverts)
            "admin": as_floats(x["admin"]),              # the DAO's admin fees on the LT's books, in BTC
            "np": as_floats(x["np"])}                    # net pressure, crvUSD


def paths():
    file = os.environ.get("YB_PATHS", str(S.ROOT / "paths" / "paths_1000.f64"))
    return np.memmap(file, dtype=np.float64, mode="r").reshape(-1, MINUTES)


def work(task):
    name, k = task
    part = RUNS / "parts" / f"{name}_{k:04d}.npz"
    if not part.exists():
        np.savez(part, **run(SETUPS[name], np.asarray(PATHS[k], float)))
    return task


if __name__ == "__main__":
    PATHS = paths()
    (RUNS / "parts").mkdir(parents=True, exist_ok=True)
    tasks = [(name, k) for k in range(len(PATHS)) for name in SETUPS]
    with multiprocessing.get_context("fork").Pool(8) as pool:
        for done, _ in enumerate(pool.imap_unordered(work, tasks, chunksize=1), start=1):
            if done % 300 == 0:
                print(done, "of", len(tasks), "runs", flush=True)
    for name in SETUPS:
        parts = [np.load(RUNS / "parts" / f"{name}_{k:04d}.npz") for k in range(len(PATHS))]
        np.savez_compressed(RUNS / f"sim_{name}.npz", t0=T0, **{key: np.array([p[key] for p in parts]) for key in ("btc", "pps", "wd", "admin", "np")})
        print(f"runs/sim_{name}.npz written:", len(parts), "paths,", HOURS, "hours each")
