"""Builds the fresh market every setup starts from and writes data/fresh_market_50m.json.

An empty cbBTC pool at price_scale = the BTC price the model's paths start from, then ONE deposit through the
simulator's port of LT.deposit, as the first deposit on chain would be: 25,000,000 crvUSD of debt and the same value
in BTC. The pool then holds $50M, half and half, and the LevAMM starts at 2x. The same share of the LT is staked as on
chain. Every setting (pool, fee policy, LevAMM, LT, crvUSD allocation) is the chain's at block 26,520,775
(data/cbbtc_state_block_26520775.json), and so is the crvUSD price.

This script needs the simulator, which is not in this repo (YB_ENGINE, see simulate.py). Its output is in data/.
"""
import json
import os
import subprocess
import sys

import style as S
from paths import START

CHAIN = json.loads((S.DATA / "cbbtc_state_block_26520775.json").read_text())
M = CHAIN["market"]
TS = int(M["snap_ts"])
PRICE = START["price"]                               # 59,048.6796875: where the model's paths start
PRICE_WEI = int(round(PRICE * 1e18))
DEBT = 25_000_000 * 10**18                           # crvUSD
BTC = DEBT * 10**8 // PRICE_WEI                      # the same value in cbBTC (8 decimals)
STAKED_SHARE = int(M["lt"]["staker_balance"]) / int(M["lt"]["supply"])        # 61.1 % on chain


def empty_market():
    """The chain's settings around an empty pool, an unused LevAMM and an LT without shares."""
    z, p, ts = "0", str(PRICE_WEI), str(TS)
    return {
        "params": M["params"],
        "state": {"bal0": z, "bal1": z, "D": z, "supply": z, "price_scale": p, "price_oracle": p, "last_prices": p,
                  "virtual_price": str(10**18), "xcp_profit": str(10**18), "lp_xcp_profit": str(10**18),
                  "last_timestamp": ts, "don_shares": z, "don_last_ts": ts, "don_expiry": z, "don_remainder": z,
                  "admin_bal0": z, "admin_bal1": z, "last_admin_claim_ts": z},
        "policy": dict(M["policy"], last_update_ts=ts, fast_ema=p, slow_ema=p, st_price_scale=p, xp0=z, xp1=z, st_D=z,
                       st_last_prices=p, cached_supply=z, amm_surplus=z),
        "amm": dict(M["amm"], collateral_amount=z, debt=z, rate_mul=str(10**18), rate_time=ts, minted=z, redeemed=z),
        "lt": dict(M["lt"], liq_admin=z, liq_total=z, liq_ideal_staked=z, liq_staked=z, supply=z, staker_balance=z,
                   amm_lp_balance=z, amm_crv=M["lt"]["allocated"], lt_crv=z),
        "self_reads": True,
    }


def outside_world():
    """What the contracts read outside the market during the deposit: the BTC price, the crvUSD price, no flash loan."""
    many = lambda v: [v] * 40
    return {"bank": many([str(PRICE_WEI), str(TS * 10**6)]), "agg_ts": many(str(TS)), "agg_lp": many(str(10**18)),
            "agg_p": many(CHAIN["crvusd_price"]), "agg_pw": many(CHAIN["crvusd_price_w"]), "basis": many(str(10**18)),
            "flash_max": many("0")}


def run(ops):
    r = subprocess.run([os.environ["YB_ENGINE"], "market"], input=json.dumps(dict(empty_market(), ops=ops)),
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("simulator: " + r.stderr[-400:])
    out = json.loads(r.stdout)
    for op in out["ops"]:
        if op.get("err"):
            sys.exit("refused: " + op["err"])
    return out


if __name__ == "__main__":
    env = outside_world()
    deposit = {"op": "lt_deposit", "ts": str(TS), "assets": str(BTC), "debt": str(DEBT), "min_shares": "0", "env": env}
    shares = int(run([deposit])["ops"][0]["ret"])
    stake = int(shares * STAKED_SHARE)
    final = run([deposit, {"op": "lt_staker_transfer", "ts": str(TS), "from_staker": False, "value": str(stake),
                           "sender_is_staker": False, "env": env}])["final"]
    policy = final["policy"]
    market = {
        "params": M["params"],
        "state": dict(final["pool"], last_admin_claim_ts="0"),
        "policy": dict(M["policy"], last_update_ts=policy["last_update_ts"], fast_ema=policy["fast_ema"],
                       slow_ema=policy["slow_ema"], st_price_scale=policy["price_scale"], xp0=policy["xp0"],
                       xp1=policy["xp1"], st_D=policy["D"], st_last_prices=policy["last_prices"],
                       cached_supply=policy["cached_supply"], amm_surplus=policy["amm_surplus"]),
        "amm": dict(M["amm"], **final["amm"]),
        "lt": dict(M["lt"], **final["lt"], amm_lp_balance=final["amm"]["collateral_amount"],
                   amm_crv=str(int(M["lt"]["allocated"]) - int(final["amm"]["debt"])), lt_crv="0"),
        "snap_ts": M["snap_ts"],
    }
    out = {"block": "none: a fresh market built from the settings of block 26520775", "unix_time": CHAIN["unix_time"],
           "market": market, "crvusd_price": CHAIN["crvusd_price"], "crvusd_price_w": CHAIN["crvusd_price_w"],
           "deposit": {"btc_1e8": str(BTC), "debt": str(DEBT), "shares": str(shares), "staked": str(stake),
                       "btc_price": PRICE}}
    (S.DATA / "fresh_market_50m.json").write_text(json.dumps(out, indent=1))
    print(f"deposit: {BTC / 1e8:.5f} BTC + {DEBT / 1e18:,.0f} crvUSD -> {shares / 1e18:.5f} LT shares, {stake / 1e18:.5f} staked")
    print(f"pool: {int(final['pool']['bal0']) / 1e18:,.0f} crvUSD + {int(final['pool']['bal1']) / 1e8:.5f} BTC at price_scale {PRICE:,.2f}")
