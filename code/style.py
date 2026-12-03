"""Shared look of the chart: colours, axes, legend."""
import datetime as dt
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CHARTS = ROOT / "charts"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BLUE = "#2a78d6"      # real, on chain
ORANGE = "#eb6834"    # today's setup / the price model's paths
GREEN = "#1baf7a"     # changed design


def setup():
    plt.rcParams.update({"font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"], "font.size": 11})


def clean(ax):
    """No box, no tick marks, light horizontal grid."""
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="both", length=0, colors=MUTED, labelsize=10)
    ax.grid(axis="y", color=GRID, lw=0.8, zorder=0)


def dates(unix_times):
    return [dt.datetime.fromtimestamp(float(t), dt.timezone.utc).replace(tzinfo=None) for t in unix_times]


def legend(fig, y, items, x=0.03):
    """One row of (colour, label) entries under the title."""
    for colour, label in items:
        fig.lines.append(plt.Line2D([x, x + 0.022], [y, y], transform=fig.transFigure, color=colour, lw=2.8, solid_capstyle="round"))
        text = fig.text(x + 0.028, y, label, fontsize=12, color=INK_2, va="center", ha="left")
        fig.canvas.draw()
        x += 0.028 + text.get_window_extent().width / fig.bbox.width + 0.03


def title(fig, y, text):
    fig.text(0.03, y, text, fontsize=15.5, color=INK, weight="bold", ha="left", va="center")
