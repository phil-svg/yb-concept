# Yield Basis: a changed design for price_scale

A chart, and the code behind it, comparing how a Yield Basis cbBTC market works today with a changed design. Three
setups run from the same fresh market, a $50M pool at perfect balance at BTC $59,049, along 1,000 one-year BTC price
paths: today's setup, concept v1 and concept v2.

![Today's setup, concept v1 and concept v2 on 1,000 paths from a fresh $50M pool](charts/fresh_50m_pool_1000_paths.png)

After one year on the 1,000 paths:

| | today's setup | concept v1 | concept v2 |
|---|---|---|---|
| LT holder vs HODL over the year, middle | +10.1 % | +7.8 % | +8.0 % |
| LT holder vs HODL, average of the 1,000 paths | +5.4 % | +16.0 % | +18.4 % |
| LT holder vs HODL, 10th to 90th percentile of paths | −30 % to +27 % | −3 % to +31 % | +1 % to +30 % |
| LT holder vs HODL, worst path | −100.0 % | −18.4 % | −18.1 % |
| LT holder vs HODL, best path | +315 % | +697 % | +1,189 % |
| paths ending above HODL | 723 of 1,000 | 790 of 1,000 | 941 of 1,000 |
| paths where the LT holder loses more than half | 56 | 0 | 0 |
| paths where withdrawals stop working | 30 | 0 | 0 |
| DAO earnings in the year, middle | 17.3 BTC | 11.0 BTC | 10.5 BTC |
| DAO earnings in the year, average of the 1,000 paths | 24.7 BTC | 22.6 BTC | 24.2 BTC |
| paths where the DAO earns under 1 BTC | 2 | 215 | 77 |
| TRD, highest hour of the year (middle path / worst path) | 18 % / 100 % | 7 % / 22 % | 6 % / 20 % |
| paths with TRD above 10 % at some hour | 698 | 188 | 166 |
| net pressure, highest day (middle path / worst path) | +$11M / +$90M | +$6M / +$33M | +$2M / +$12M |

## The changes

The basic idea stays the same: BTC sits in a Curve pool next to borrowed crvUSD at 2x leverage, and Pyth supplies
the price. The Pyth fee stays at 87.5 % of a swapper's edge. Seven things change in concept v1.

**New behaviour (needs new contracts)**

1. **New price_scale rule.** It stays parked while the price is close. Once the gap passes about one normal day's
   move (never more than 6 %), it walks back slowly, 0.1 % per step, and parks again. Today it steps towards a
   smoothed price, and only if the pool can pay for the step.
2. **Mint and repay with each move.** The LevAMM itself mints crvUSD into the pool when price_scale goes up and
   repays it when it goes down. There is no step budget and no arbitrageur in between.

**Settings**

3. Fee cap: 2 % → 10 %.
4. LevAMM fee: 1.8 % → 5 %.
5. Base swap fee: 0.30 % → 0.60 %.
6. Borrow rate: 1.1 % → 0.
7. Pool concentration: A = 5 → 15.

## Concept v2

Concept v1 with one more change.

8. **A tighter stop.** price_scale starts walking back once the gap passes 0.4 of a normal day's move (about 1 %)
   instead of 1.15 (about 3 %). The upper limit of 6 % stays.

price_scale then follows the market more closely, so the pool's holdings swing less and less crvUSD moves in and out
of the market. On the 1,000 paths the highest day of net pressure on the worst path falls from +$33M to +$12M, 941
paths end above HODL instead of 790, and the DAO earns half a BTC a year less in the middle case.

## What the chart is

- **A simulation.** Only arbitrageurs trade: one against the pool, one who re-levers the LevAMM. There are no
  ordinary swappers and no liquidators.
- **Model paths.** The paths come from a price model (`code/paths.py`). At 15 minutes to 1 hour they swing back more
  than BTC did between 25 May and 2 Dec 2026, and a parked price_scale earns from swing-backs. All 1,000 start at
  BTC's price of 29 Nov 2026 12:01 UTC, $59,049.
- **A fresh start.** Every setup starts from the same new market: an empty pool at price_scale = $59,049, then one
  deposit of 423.38 BTC with 25,000,000 crvUSD of debt. The pool then holds $50M, half and half, and the LevAMM stands
  at 2x. Every setting is the chain's at block 26,520,775, and the crvUSD price is held at its value there (0.9966).
  In the two concept versions every change is on from the first minute. The chart says nothing about switching an
  existing market over.
- **Gain vs HODL.** Counted from the deposit: what a withdrawal pays after the year against the BTC put in.
- **TRD.** The temporary redemption discount: how far a withdrawal pays below pricePerShare.
- **Where withdrawals stop.** On 30 paths today's setup reaches a state in which a withdrawal reverts. From that
  hour the LT holder is counted at −100 %, and the DAO's earnings are counted up to it. On 25 of the 30 the last
  withdrawal that still worked paid under 5 % of the deposit; on the other five it paid 10 % to 52 %.
- **The lending limit.** The LevAMM cannot lend more crvUSD than it was allocated ($100M). On 26 of the 1,000 paths
  the concepts reach it and re-lever trades are refused. Their worst path (−18 %) is one of these: at its highest, BTC
  stands at ten times its start.
- **Averages.** The averages and the best paths are carried by a few deep crashes. Where BTC loses 90 % and more,
  earnings counted in BTC become very large (on the best path BTC ends at 4 % of its start). The middle and the
  10th-to-90th range say more.
- **The axes.** The y-axes are set from the first 200 paths, so the most extreme of the 1,000 run out of the frame.
  The note in each panel gives their values.

## Code

```
code/paths.py          the price model: writes the BTC paths
code/fresh_market.py   builds the fresh $50M market -> data/fresh_market_50m.json
code/simulate.py       runs the three setups along the 1,000 paths -> runs/
code/chart.py          draws the chart from the runs
code/table.py          prints the table from the runs
code/style.py          colours, axes, legend
data/                  BTC's minute history, the price model's weights, the chain's settings, the fresh market
```

The price model runs from the data in this repo (Python with numpy and matplotlib):

```
cd code
python paths.py
```

`paths.py` is the price model. It stitches each one-year path together from blocks of BTC's real one-minute history
(Binance, 1 Dec 2017 to 29 Sep 2026). A block is 3 to 10 days long and starts and ends only at a calm minute, and
the next block is drawn from the stretches of the history whose volatility is closest to the path's own. Run as
above it writes the 1,000 paths of the chart into `paths/` (4.2 GB); `python paths.py 200 20261118 out.f64` writes
any number of paths from any seed.

`fresh_market.py` and `simulate.py` need the simulator, which is not in this repo (a wei-exact C++ port of the Yield
Basis contracts with the changed design's rules added). `simulate.py` holds the exact settings of concept v1 and
concept v2. The 3,000 runs it writes (about 320 MB) are not in this repo either, so `chart.py` and `table.py` run
only after the simulation.
