# Yield Basis: a changed design for price_scale

A chart, and the code behind it, comparing how the Yield Basis cbBTC market works today with a changed design, both
run from the market's real state on 29 Nov 2026 (block 26,520,775) along 35 one-year BTC price paths. Concept v2
changes one more thing, a tighter stop; the second chart runs today's setup, concept v1 and concept v2 along 200 paths.

![Today's setup against the changed design](charts/today_vs_changed_design.png)

![Today's setup, concept v1 and concept v2 on 200 paths](charts/three_versions_200_paths.png)

After one year on the 35 paths (first chart; the changed design there is concept v1):

| | today's setup | changed design |
|---|---|---|
| LT value, middle | 1.11 | 0.99 |
| LT holder vs HODL, middle | +5 % | −2 % |
| LT holder vs HODL, worst path | −100 % | −17 % |
| paths ending above HODL | 22 of 35 | 15 of 35 |
| DAO earnings added, middle | 14 BTC | 12 BTC |
| net pressure, highest day (middle path / worst path) | +$31M / +$43M | +$6M / +$22M |

After one year on the 200 paths (second chart):

| | today's setup | concept v1 | concept v2 |
|---|---|---|---|
| LT value, middle | 1.12 | 1.00 | 0.99 |
| LT holder vs HODL over the year, middle | +19.2 % | +10.0 % | +9.9 % |
| LT holder vs HODL, average of the 200 paths | +2.2 % | +14.3 % | +15.1 % |
| LT holder vs HODL, 10th to 90th percentile of paths | −100 % to +37 % | −1 % to +32 % | +4 % to +29 % |
| LT holder vs HODL, worst path | −100 % | −7.7 % | −1.7 % |
| LT holder vs HODL, best path | +131 % | +126 % | +211 % |
| paths ending above HODL | 148 of 200 | 175 of 200 | 197 of 200 |
| paths wiped out | 23 | 0 | 0 |
| DAO earnings in the year, middle | 14.0 BTC | 12.9 BTC | 10.7 BTC |
| DAO earnings in the year, average of the 200 paths | 17.3 BTC | 18.2 BTC | 17.9 BTC |
| paths where the DAO earns under 1 BTC | 26 | 40 | 11 |
| net pressure, highest day (middle path / worst path) | +$28M / +$105M | +$6M / +$19M | +$2M / +$7M |

## The changes

The basic idea stays the same: BTC sits in a Curve pool next to borrowed crvUSD at 2x leverage, and Pyth supplies
the price. The Pyth fee stays at 87.5 % of a swapper's edge. Nine things change in concept v1.

**New behaviour (needs new contracts)**

1. **One-time catch-up.** price_scale is walked to the market price now, 0.1 % per step. The hidden 10 % loss
   becomes visible: LT value goes from 1.01 to 0.91.
2. **New price_scale rule.** It stays parked while the price is close. Once the gap passes about one normal day's
   move (never more than 6 %), it walks back slowly and parks again. Today it steps towards a smoothed price, and
   only if the pool can pay for the step.
3. **Mint and repay with each move.** The LevAMM itself mints crvUSD into the pool when price_scale goes up and
   repays it when it goes down. There is no step budget and no arbitrageur in between.
4. **Fresh LT books after the catch-up.** The DAO's cut applies to every gain from the new level. The stakers' loss
   is not made up.

**Settings**

5. Fee cap: 2 % → 10 %.
6. LevAMM fee: 1.8 % → 5 %.
7. Base swap fee: 0.30 % → 0.60 %.
8. Borrow rate: 1.1 % → 0.
9. Pool concentration: A = 5 → 15, switched after the catch-up.

## Concept v2

Concept v1 with one more change.

10. **A tighter stop.** price_scale starts walking back once the gap passes 0.4 of a normal day's move (about 1 %)
    instead of 1.15 (about 3 %). The upper limit of 6 % stays.

price_scale then follows the market more closely, so the pool's holdings swing less and less crvUSD moves in and out
of the market. On the 200 paths the highest day of net pressure on the worst path falls from +$19M to +$7M, the worst
result for an LT holder improves from −7.7 % to −1.7 %, and the DAO earns about 2 BTC a year less in the middle case.

## What the charts are

- **A simulation.** Only arbitrageurs trade: one against the pool, one who re-levers the LevAMM. There are no
  ordinary swappers.
- **Model paths.** The paths come from a price model (`code/paths.py`). At 15 minutes to 1 hour they swing back more than BTC did
  between 25 May and 2 Dec 2026, and a parked price_scale earns from swing-backs. The first chart uses 35 paths (one
  of the model's first 36 was left out); the second uses 200 paths from the same model and the same start, that one
  included.
- **A real start.** Every setup starts from the chain state at block 26,520,775. At that block the simulator's LT
  value equals the chain's (1.01395), and its withdraw value is 0.89995 against 0.89946 on chain.
- **History.** The blue lines are read from Ethereum mainnet (the cbBTC market's pool, LevAMM and LT) and from
  Binance.
- **Where the count starts.** In the first chart and table, gain vs HODL is counted from 19 Aug 2026, where the
  on-chain series begin, so every path starts about 11 % down. In the 200-path chart and table it is counted from
  the start block, so they show what the year itself adds.
- **Wiped-out paths.** Where today's setup loses everything, the path stays at −100 % in the 200-path chart, and
  the DAO's earnings are counted up to that moment.

## Code

```
code/chart.py      draws the first chart
code/paths.py      the price model: writes the BTC paths
code/simulate.py   runs both setups along the 35 paths -> data/sim_*.npz
code/style.py      colours, axes, legend
data/              what the first chart and the price model read
```

The chart script and the price model run from the data in this repo (Python with numpy and matplotlib):

```
cd code
python chart.py
python paths.py
```

`paths.py` is the price model. It stitches each one-year path together from blocks of BTC's real one-minute history
(Binance, 1 Dec 2017 to 29 Sep 2026). A block is 3 to 10 days long and starts and ends only at a calm minute, and
the next block is drawn from the stretches of the history whose volatility is closest to the path's own. Run as
above it writes the 36 paths behind the first chart into `paths/` (150 MB);
`python paths.py 200 20261118 out.f64` writes the 200 paths of the second chart (840 MB).

`simulate.py` needs the simulator, which is not in this repo (a wei-exact C++ port of the Yield Basis contracts with
the changed design's rules added), and the paths that `paths.py` writes. Its outputs are in `data/`. It also holds
the exact settings of concept v1; concept v2 is the same with the rule's `k` set to 0.4.

The 200-path chart is drawn with the same chart code from runs that are not in this repo (about 60 MB).
