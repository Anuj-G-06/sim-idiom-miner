"""Motivation figure: one idiom before and after its PEP, and the gap SIM covers.

    python paper_artifacts/figures/motivation.py      # writes motivation.pdf beside this file

Main panel (what SIM measures): lines of code across the corpus that use each form of PEP 604's
idiom, month by month: Optional[X] / Union[X, Y] (legacy) and X | None (modern). Before Python
3.10 there is almost only the legacy form; after it, the modern form grows as projects' minimum
Python allows it. Strip below (what is known): without SIM, at most a one-off count by hand
before a release and nothing after; with SIM, every commit, both forms.

Every number marked DUMMY is a placeholder, shaped to be plausible for 2,000 projects. Replace
them with SIM's monthly counts for PEP 604 in the corpus, then set DUMMY = False; until then the
figure says "illustrative data".
"""

import datetime as dt
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

DUMMY = True

# ------------------------------------------------------------------ data
START, END = dt.date(2020, 1, 1), dt.date(2026, 11, 1)   # the corpus window: 2020 to the pins
RELEASE = dt.date(2021, 10, 4)                            # Python 3.10, which shipped PEP 604
HAND_COUNT = dt.date(2020, 3, 1)                          # DUMMY: where a one-off count would sit
LEGACY_CODE, MODERN_CODE = "Optional[X]", "X | None"

MONTHS = [dt.date(START.year + (START.month - 1 + i) // 12, (START.month - 1 + i) % 12 + 1, 1)
          for i in range((END.year - START.year) * 12 + END.month - START.month + 1)]


def years_since_start(d: dt.date) -> float:
    return (d - START).days / 365.25


# DUMMY, in thousands of lines across the corpus at each month: typed code grows ~9% a year;
# the modern share follows a slow S-curve (projects adopt once their floor reaches 3.10, or
# early through `from __future__ import annotations`), crossing half around early 2026.
TOTAL = [120 * math.exp(0.09 * years_since_start(m)) for m in MONTHS]
SHARE = [0.85 / (1 + math.exp(-1.2 * (years_since_start(m) - 5.6))) for m in MONTHS]
MODERN = [t * s for t, s in zip(TOTAL, SHARE)]
LEGACY = [t - m for t, m in zip(TOTAL, MODERN)]

# ------------------------------------------------------------------ style (dataviz reference palette)
MODERN_C = "#257de0"   # categorical slot 1
LEGACY_C = "#f47230"   # categorical slot 2 (below 3:1 on white: the end labels carry it)
INK, INK2 = "#191919", "#666666"
GRID, AXIS, HATCH = "#e7e7e7", "#c2c2c2", "#c2c2c2"
MONO = "DejaVu Sans Mono"

plt.rcParams.update({
    "font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 7,
    "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2,
    "ytick.major.size": 2, "hatch.linewidth": 0.5, "pdf.fonttype": 42, "ps.fonttype": 42,
})


def end_label(ax, y: float, name: str, code: str) -> None:
    """A series' name and code at its line's right end, in text ink."""
    x = END + dt.timedelta(days=45)
    ax.text(x, y + 6, name, color=INK, fontsize=6.5, va="center", ha="left", clip_on=False)
    ax.text(x, y - 7, code, color=INK, fontsize=6, fontfamily=MONO, va="center", ha="left", clip_on=False)


def main() -> Path:
    fig, (ax, strip) = plt.subplots(2, 1, figsize=(3.12, 2.45), sharex=True,
                                    gridspec_kw={"height_ratios": [3.4, 1], "hspace": 0.12})
    fig.subplots_adjust(left=0.13, right=0.80, top=0.97, bottom=0.09)

    # ---------------------------------------------------------------- what SIM measures
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.plot(MONTHS, LEGACY, color=LEGACY_C, linewidth=1.5, solid_capstyle="round")
    ax.plot(MONTHS, MODERN, color=MODERN_C, linewidth=1.5, solid_capstyle="round")
    ax.set_ylim(0, 200)
    ax.set_yticks([0, 50, 100, 150, 200])
    ax.set_ylabel("lines using each form\n(thousands, across the corpus)")
    ax.legend(handles=[Line2D([], [], color=LEGACY_C, linewidth=1.5, label="legacy form"),
                       Line2D([], [], color=MODERN_C, linewidth=1.5, label="modern form")],
              loc="upper right", bbox_to_anchor=(1.0, 1.03), frameon=False, fontsize=6.5, handlelength=1.4,
              borderaxespad=0.1, labelcolor=INK)
    end_label(ax, LEGACY[-1], "legacy", LEGACY_CODE)
    end_label(ax, MODERN[-1], "modern", MODERN_CODE)
    ax.annotate("early use via\n__future__", xy=(dt.date(2021, 3, 1), 2), xytext=(dt.date(2020, 2, 1), 28),
                color=INK2, fontsize=6, ha="left", va="bottom",
                arrowprops={"arrowstyle": "-", "color": INK2, "linewidth": 0.5, "relpos": (0.5, 0)})

    # ---------------------------------------------------------------- what is known
    for side in ("top", "right", "left"):
        strip.spines[side].set_visible(False)
    strip.set_ylim(-0.6, 1.6)
    strip.set_yticks([1, 0], ["without SIM", "with SIM"])
    strip.tick_params(axis="y", length=0)
    strip.plot([HAND_COUNT], [1], marker="o", markersize=4, markerfacecolor="white", markeredgecolor=INK, markeredgewidth=0.8)
    strip.text(HAND_COUNT + dt.timedelta(days=45), 1, "one-off\nhand count", color=INK2, fontsize=6, va="center", ha="left",
               linespacing=0.95)
    strip.barh(1, (END - RELEASE).days, left=RELEASE, height=0.55, facecolor="none", edgecolor=HATCH, hatch="//////", linewidth=0)
    strip.text(RELEASE + (END - RELEASE) / 2, 1, " not measured ", color=INK2, fontsize=6, va="center", ha="center",
               bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.6})
    strip.barh(0, (END - START).days, left=START, height=0.55, color=INK, linewidth=0)
    strip.text(START + (END - START) / 2, 0, "every commit, both forms", color="white", fontsize=6, va="center", ha="center")

    # ---------------------------------------------------------------- the release, through both
    for a in (ax, strip):
        a.axvline(RELEASE, color=INK2, linewidth=0.7, linestyle=(0, (3, 2)), zorder=0.5)
    ax.text(RELEASE + dt.timedelta(days=30), 196, "Python 3.10\n(PEP 604)", color=INK, fontsize=6.5, va="top", ha="left")

    strip.set_xlim(START, END)
    strip.xaxis.set_major_locator(mdates.YearLocator())
    strip.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    if DUMMY:
        fig.text(0.995, 0.005, "illustrative data", ha="right", va="bottom", color="#ec4647", fontsize=5.5, style="italic")

    out = Path(__file__).with_suffix(".pdf")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.02)
    return out


if __name__ == "__main__":
    print(main())
