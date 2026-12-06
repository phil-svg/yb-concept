"""The chart: a fresh cbBTC market ($50M pool at perfect balance) run as today's setup, concept v1 and concept v2
along the price model's 1,000 one-year paths.

The thin lines are the paths, the bold line their middle at each moment. The y-axes are set from the first 200 paths,
so the most extreme of the 1,000 run out of the frame; the note in each panel gives their values.

Reads runs/sim_today.npz, runs/sim_concept_v1.npz and runs/sim_concept_v2.npz, which simulate.py writes.
"""
import json
import warnings

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

import style as S

EVERY = 6                 # a thin line is drawn from every 6th hour
AXES_FROM = 200           # the y-axes are set from the first 200 paths
THIN = 0.07               # how faint one thin line is

DEPOSIT = json.loads((S.DATA / "fresh_market_50m.json").read_text())["deposit"]
BTC_IN = int(DEPOSIT["btc_1e8"]) / 1e8 / (int(DEPOSIT["shares"]) / 1e18)      # BTC put in per LT share: what HODL keeps

ROWS = [("pps", "LT value: pricePerShare"),
        ("gain", "gain vs HODL for an LT holder who deposits at the start: what a withdrawal pays against holding the BTC"),
        ("trd", "TRD (temporary redemption discount): how far a withdrawal pays below pricePerShare"),
        ("dao", "YB DAO earnings from the start: admin fees accrued")]
COLUMNS = (("TODAY'S SETUP", S.ORANGE), ("CONCEPT V1", S.GREEN), ("CONCEPT V2", S.GREEN))


def load_sim(name):
    """One setup's runs as the series the chart draws. On a path where withdrawals stop working the LT holder is
    counted as having lost everything from that hour, and the DAO's earnings are counted up to it."""
    z = np.load(S.ROOT / "runs" / f"sim_{name}.npz")
    wd, pps, admin, pressure = (z[k].astype(float) for k in ("wd", "pps", "admin", "np"))
    dead = np.zeros(len(wd), bool)
    with np.errstate(all="ignore"):
        trd = (1 - wd / pps) * 100
    for i in range(len(wd)):
        k = np.where(np.isfinite(wd[i]))[0][-1]                    # the last hour a withdrawal works
        if k < wd.shape[1] - 1:
            dead[i] = True
            pps[i, k + 1:] = np.nan
            pressure[i, k + 1:] = np.nan
            admin[i, k + 1:] = admin[i, k]
            wd[i, k + 1:] = 0.0
            trd[i, k + 1:] = 100.0
    return {"t": int(z["t0"]) + 3600.0 * np.arange(wd.shape[1]), "btc": z["btc"].astype(float) / 1e3, "pps": pps,
            "gain": (wd / BTC_IN - 1) * 100, "dao": admin - admin[:, :1], "added": admin[:, -1] - admin[:, 0],
            "np": pressure / 1e6, "dead": dead, "trd": trd}


def last(y):
    return y[np.isfinite(y)][-1]


def month_axis(ax):
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(9, 12, 3, 6)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))


def note(ax, text):
    ax.text(0.012, 0.965, text, transform=ax.transAxes, va="top", ha="left", fontsize=11, color=S.INK, zorder=6, bbox=dict(fc=S.SURFACE, ec="none", pad=2.5, alpha=0.85))


def fan(ax, x, paths, colour, every=EVERY):
    """Every path thin, the middle of the paths bold. Returns each path's last value and the middle's."""
    S.clean(ax)
    xs = x[::every]
    for y in paths:
        ax.plot(xs, y[::every], color=colour, lw=0.5, alpha=THIN, zorder=2)
    middle = np.nanmedian(paths, 0)
    ax.plot(x, middle, color=S.SURFACE, lw=4.4, zorder=3, solid_capstyle="round")
    ax.plot(x, middle, color=colour, lw=2.4, zorder=4, solid_capstyle="round")
    return np.array([last(y) for y in paths]), last(middle)


def day_averages(y):
    days = y.shape[1] // 24
    with np.errstate(all="ignore"):
        return np.nanmean(y[:, :days * 24].reshape(len(y), days, 24), 2)


def chart(out, sims, title):
    n = len(sims[0]["gain"])
    fig = plt.figure(figsize=(25, 23.4), facecolor=S.SURFACE)
    gs = fig.add_gridspec(6, 3, left=0.042, right=0.99, top=0.929, bottom=0.027, hspace=0.30, wspace=0.035, height_ratios=[0.8, 1, 1, 1, 1, 1])
    x = np.array(S.dates(sims[0]["t"]))

    # ---- top: the BTC paths
    top = fig.add_subplot(gs[0, :])
    S.clean(top)
    for y in sims[0]["btc"]:
        top.plot(x[::EVERY], y[::EVERY], color=S.MUTED, lw=0.5, alpha=THIN * 1.4, zorder=2)
    top.plot(x, np.nanmedian(sims[0]["btc"], 0), color=S.INK_2, lw=1.8, zorder=4)
    top.set_yscale("log")
    top.minorticks_off()
    lo, hi = np.nanmin(sims[0]["btc"]), np.nanmax(sims[0]["btc"])
    ticks = [v for v in (2, 4, 8, 15, 30, 60, 120, 240, 480) if lo * 0.9 <= v <= hi * 1.1]
    top.set_yticks(ticks)
    top.set_yticklabels([f"${v}k" for v in ticks])
    top.set_ylim(lo * 0.85, hi * 1.18)
    month_axis(top)
    top.set_title(f"BTC price: the model's {n:,} paths from 29 Nov 2026 and their middle (the same paths for all three setups)", loc="left", fontsize=12.5, color=S.INK_2, pad=8)

    # ---- four rows, one panel a setup
    for r, (key, name) in enumerate(ROWS, start=1):
        axs = [fig.add_subplot(gs[r, 0])]
        axs += [fig.add_subplot(gs[r, k], sharey=axs[0]) for k in (1, 2)]
        for ax, sim, (head, colour) in zip(axs, sims, COLUMNS):
            end, middle = fan(ax, x, sim[key], colour)
            if key == "pps":
                text = f"after a year:  middle {middle:.2f}   ·   lowest {np.nanmin(end):.2f}   ·   highest {np.nanmax(end):.2f}"
            elif key == "gain":
                text = (f"over the year:  middle {np.median(end):+.1f} %   ·   average {end.mean():+.1f} %   ·   worst {end.min():+.0f} %   ·   best {end.max():+.0f} %\n"
                        f"{int((end > 0).sum())} of {n:,} paths above 0   ·   withdrawals stop working on {int(sim['dead'].sum())}")
            elif key == "trd":
                with np.errstate(all="ignore"):
                    peak = np.nanmax(sim[key], 1)
                text = (f"after a year:  middle {np.median(end):.1f} %   ·   highest in the year:  middle path {np.median(peak):.0f} %,  worst path {peak.max():.0f} %\n"
                        f"{int((peak > 10).sum())} of {n:,} paths above 10 % at some hour")
            else:
                text = f"earned in the year:  middle {np.median(sim['added']):.1f} BTC   ·   average {sim['added'].mean():.1f} BTC   ·   most {sim['added'].max():.0f} BTC"
            ax.text(0.012, 0.965, text, transform=ax.transAxes, va="top", ha="left", fontsize=11, color=S.INK, zorder=6, linespacing=1.5, bbox=dict(fc=S.SURFACE, ec="none", pad=2.5, alpha=0.85))
            month_axis(ax)
            if key in ("gain", "trd"):
                ax.axhline(0, color=S.MUTED, lw=1.0, zorder=1)
            if r == 1:
                ax.annotate(head, (1.0, 1.0), xycoords="axes fraction", xytext=(0, 9), textcoords="offset points", ha="right", va="bottom", fontsize=11.5, color=S.INK, weight="bold")
        hi = max(np.nanmax(s[key][:AXES_FROM]) for s in sims)
        lo = min(np.nanmin(s[key][:AXES_FROM]) for s in sims)
        pad = (hi - lo) * 0.14
        axs[0].set_ylim(0 if key == "dao" else (max(-108, lo - pad * 0.3) if key == "gain" else (-4 if key == "trd" else lo - pad * 0.3)), 118 if key == "trd" else hi + pad)
        for a in axs[1:]:
            plt.setp(a.get_yticklabels(), visible=False)
        if key == "gain":
            axs[0].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f} %"))
        if key == "trd":
            axs[0].set_yticks([0, 25, 50, 75, 100])
            axs[0].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} %"))
        if key == "dao":
            axs[0].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} BTC"))
        axs[0].set_title(name, loc="left", fontsize=12.5, color=S.INK_2, pad=8)

    # ---- bottom row: net pressure, as day averages
    axs = [fig.add_subplot(gs[5, 0])]
    axs += [fig.add_subplot(gs[5, k], sharey=axs[0]) for k in (1, 2)]
    days = sims[0]["np"].shape[1] // 24
    x_day = np.array([x[d * 24 + 12] for d in range(days)])
    warnings.simplefilter("ignore", RuntimeWarning)
    daily = [day_averages(s["np"]) for s in sims]
    for ax, y, (head, colour) in zip(axs, daily, COLUMNS):
        end, middle = fan(ax, x_day, y, colour, every=1)
        peak = np.nanmax(y[:, 7:], 1)
        note(ax, f"after a year:  middle {round(middle) + 0.0:+.0f}M   ·   highest day after the first week:  middle path {np.median(peak):+.0f}M,  worst path {np.nanmax(peak):+.0f}M")
        ax.axhline(0, color=S.MUTED, lw=1.0, zorder=1)
        month_axis(ax)
    hi = max(np.nanmax(y[:AXES_FROM]) for y in daily)
    lo = min(np.nanmin(y[:AXES_FROM]) for y in daily)
    axs[0].set_ylim(lo - (hi - lo) * 0.05, hi + (hi - lo) * 0.14)
    for a in axs[1:]:
        plt.setp(a.get_yticklabels(), visible=False)
    axs[0].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}M"))
    axs[0].set_title("net pressure on crvUSD, cbBTC market (day averages): crvUSD the market borrowed that is not sitting in its pool", loc="left", fontsize=12.5, color=S.INK_2, pad=8)

    S.title(fig, 0.983, title)
    S.legend(fig, 0.961, ((S.ORANGE, "today's setup"), (S.GREEN, "concept")))
    fig.savefig(out, dpi=120, facecolor=S.SURFACE)
    plt.close(fig)


if __name__ == "__main__":
    S.setup()
    S.CHARTS.mkdir(exist_ok=True)
    sims = [load_sim(name) for name in ("today", "concept_v1", "concept_v2")]
    chart(S.CHARTS / "fresh_50m_pool_1000_paths.png", sims,
          "Yield Basis cbBTC from a fresh \\$50M pool at perfect balance (BTC \\$59,049) on 1,000 paths: today's setup, concept v1 and concept v2")
    print("charts/fresh_50m_pool_1000_paths.png written")
