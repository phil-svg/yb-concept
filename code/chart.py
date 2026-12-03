"""The chart: the cbBTC market from its real state of 29 Nov 2026 along the price model's 35 one-year paths,
today's setup (left) against the changed design (right).

Blue is what happened on chain since 19 Aug 2026; the thin lines are the 35 simulated paths, the bold line their
middle at each moment.

Reads data/btc_real_hourly.csv, data/cbbtc_history.json, data/sim_today.npz and data/sim_changed_design.npz.
"""
import json

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

import style as S

START = 1787097600          # 19 Aug 2026 00:00 UTC: where the on-chain series begin


def load():
    h = json.loads((S.DATA / "cbbtc_history.json").read_text())
    seam = h["start_of_model_paths"]                     # 29 Nov 2026 12:01 UTC
    btc = np.loadtxt(S.DATA / "btc_real_hourly.csv", delimiter=",", skiprows=1)
    btc = btc[(btc[:, 0] >= START) & (btc[:, 0] <= seam)]
    lt_t = np.array(h["lt"]["t"], float)
    pps = np.array(h["lt"]["price_per_share"])
    withdraw = np.array(h["lt"]["withdraw_per_share"])
    return {
        "seam": seam,
        "btc": (btc[:, 0], btc[:, 1] / 1e3),
        "pps": (lt_t, pps),
        "gain": (lt_t, (withdraw / withdraw[0] - 1) * 100),                   # against holding the BTC since 19 Aug
        "dao": (np.array(h["dao"]["t"], float), np.array(h["dao"]["cumulative_btc"])),
        "np": (np.array(h["net_pressure"]["t"], float), np.array(h["net_pressure"]["usd"]) / 1e6),
        "withdraw_19aug": withdraw[0],
    }


def load_sim(name, hist):
    """Hourly results per path, turned into the series the chart shows."""
    z = np.load(S.DATA / name)
    admin = z["admin"].astype(float)
    return {
        "t": int(z["t0"]) + 3600.0 * np.arange(z["pps"].shape[1]),
        "btc": z["btc"].astype(float) / 1e3,
        "pps": z["pps"].astype(float),
        "gain": (z["wd"].astype(float) / hist["withdraw_19aug"] - 1) * 100,
        "dao": hist["dao"][1][-1] + (admin - admin[:, :1]),                   # carried on from what the DAO has on chain
        "np": z["np"].astype(float) / 1e6,
    }


def last(y):
    return y[np.isfinite(y)][-1]


def fan(ax, x, paths, colour, hist_xy, seam, step=False):
    """History in blue, every path thin, the middle of the paths bold. Returns each path's last value and the middle's."""
    S.clean(ax)
    for y in paths:
        ax.plot(x, y, color=colour, lw=0.7, alpha=0.42, zorder=2)
    middle = np.nanmedian(paths, 0)
    ax.plot(x, middle, color=colour, lw=2.6, zorder=4, solid_capstyle="round")
    hx, hy = hist_xy
    (ax.step if step else ax.plot)(S.dates(hx), hy, color=S.BLUE, lw=2.2, zorder=5, **({"where": "post"} if step else {}))
    ax.axvline(S.dates([seam])[0], color=S.MUTED, lw=1.0, zorder=1)
    return np.array([last(y) for y in paths]), last(middle)


def month_axis(ax):
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(9, 12, 3, 6)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))


def note(ax, text):
    ax.text(0.012, 0.965, text, transform=ax.transAxes, va="top", ha="left", fontsize=11, color=S.INK, zorder=6, bbox=dict(fc=S.SURFACE, ec="none", pad=2.5, alpha=0.85))


def chart(out, hist, today, changed):
    fig = plt.figure(figsize=(17, 19.5), facecolor=S.SURFACE)
    gs = fig.add_gridspec(5, 2, left=0.06, right=0.985, top=0.915, bottom=0.032, hspace=0.30, wspace=0.05, height_ratios=[0.8, 1, 1, 1, 1])
    x = S.dates(today["t"])
    seam = hist["seam"]

    # the price paths, the same for both setups
    top = fig.add_subplot(gs[0, :])
    S.clean(top)
    for y in today["btc"]:
        top.plot(x, y, color=S.MUTED, lw=0.7, alpha=0.45, zorder=2)
    top.plot(S.dates(hist["btc"][0]), hist["btc"][1], color=S.BLUE, lw=2.2, zorder=5)
    top.axvline(S.dates([seam])[0], color=S.MUTED, lw=1.0, zorder=1)
    top.set_yscale("log")
    top.minorticks_off()
    ticks = [25, 40, 60, 80, 120, 160, 240]
    top.set_yticks(ticks)
    top.set_yticklabels([f"${v}k" for v in ticks])
    top.set_ylim(22, 300)
    month_axis(top)
    top.set_title("BTC price: real to 29 Nov 2026, then the model's 35 paths (the same paths for both setups)", loc="left", fontsize=12.5, color=S.INK_2, pad=8)

    rows = [("pps", "LT value: pricePerShare", lambda v: f"{v:.2f}", None, 0.84, False),
            ("gain", "gain vs HODL for an LT holder: what a withdrawal pays against holding the BTC, since 19 Aug", lambda v: f"{v:+.0f} %", lambda v, _: f"{v:+.0f} %", -105, False),
            ("dao", "YB DAO earnings since 19 Aug: admin fees claimed + accrued", lambda v: f"{v:.0f} BTC", lambda v, _: f"{v:.0f} BTC", 0, True)]
    for r, (key, name, fmt, tick_fmt, floor, step) in enumerate(rows, start=1):
        left = fig.add_subplot(gs[r, 0])
        right = fig.add_subplot(gs[r, 1], sharey=left)
        for ax, sim, colour in ((left, today, S.ORANGE), (right, changed, S.GREEN)):
            end, middle = fan(ax, x, sim[key], colour, hist[key], seam, step)
            text = f"after a year:  middle {fmt(middle)}   ·   worst {fmt(np.nanmin(end))}   ·   best {fmt(np.nanmax(end))}"
            if key == "gain":
                text += f"   ·   {int((end > 0).sum())} of {len(end)} paths above 0"
            note(ax, text)
            month_axis(ax)
        hi = max(np.nanmax(today[key]), np.nanmax(changed[key]))
        lo = min(np.nanmin(today[key]), np.nanmin(changed[key]), np.nanmin(hist[key][1]))
        pad = (hi - lo) * 0.12
        left.set_ylim(0 if key == "dao" else max(lo - pad * 0.3, floor), hi + pad)
        plt.setp(right.get_yticklabels(), visible=False)
        if tick_fmt:
            left.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(tick_fmt))
        if key == "gain":
            left.axhline(0, color=S.MUTED, lw=1.0, zorder=1)
            right.axhline(0, color=S.MUTED, lw=1.0, zorder=1)
        left.set_title(name, loc="left", fontsize=12.5, color=S.INK_2, pad=8)
        if r == 1:
            for ax, head in ((left, "TODAY'S SETUP"), (right, "CHANGED DESIGN")):
                ax.annotate(head, (1.0, 1.0), xycoords="axes fraction", xytext=(0, 9), textcoords="offset points", ha="right", va="bottom", fontsize=11.5, color=S.INK, weight="bold")

    # net pressure, as day averages
    left = fig.add_subplot(gs[4, 0])
    right = fig.add_subplot(gs[4, 1], sharey=left)
    days = today["np"].shape[1] // 24
    x_day = [x[d * 24 + 12] for d in range(days)]
    daily = lambda y: np.nanmean(y[:, :days * 24].reshape(len(y), days, 24), 2)
    np_today, np_changed = daily(today["np"]), daily(changed["np"])
    for ax, y, colour in ((left, np_today, S.ORANGE), (right, np_changed, S.GREEN)):
        end, middle = fan(ax, x_day, y, colour, hist["np"], seam)
        peak = np.nanmax(y[:, 7:], 1)                          # each path's highest day after the first week
        note(ax, f"after a year:  middle {middle:+.0f}M   ·   highest day after the first week:  middle path {np.median(peak):+.0f}M,  worst path {np.nanmax(peak):+.0f}M")
        ax.axhline(0, color=S.MUTED, lw=1.0, zorder=1)
        month_axis(ax)
    hi = max(np.nanmax(np_today), np.nanmax(np_changed), hist["np"][1].max())
    lo = min(np.nanmin(np_today), np.nanmin(np_changed), hist["np"][1].min())
    left.set_ylim(lo - (hi - lo) * 0.05, hi + (hi - lo) * 0.14)
    plt.setp(right.get_yticklabels(), visible=False)
    left.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}M"))
    left.set_title("net pressure on crvUSD, cbBTC market (day averages): crvUSD the market borrowed that is not sitting in its pool", loc="left", fontsize=12.5, color=S.INK_2, pad=8)

    S.title(fig, 0.98, "Yield Basis cbBTC from the real state of 29 Nov 2026: today's setup against the changed design")
    S.legend(fig, 0.953, ((S.BLUE, "real, on chain"), (S.ORANGE, "today's setup"), (S.GREEN, "changed design")))
    fig.savefig(out, dpi=150, facecolor=S.SURFACE)
    plt.close(fig)


if __name__ == "__main__":
    S.setup()
    S.CHARTS.mkdir(exist_ok=True)
    hist = load()
    chart(S.CHARTS / "today_vs_changed_design.png", hist, load_sim("sim_today.npz", hist), load_sim("sim_changed_design.npz", hist))
    print("chart written to", S.CHARTS)
