"""RQ2 cost figure: mean cumulative generation cost per Python release, incremental vs from scratch.

    python paper_artifacts/figures/cost_rq2.py      # writes cost_rq2.pdf beside this file

Data: paper_artifacts/evaluation/results/analysis_ablation.json, the archived token-based USD
cost of each rule run at each release (key "<run>|<version>"). Incremental runs are the
`-final` arms, from-scratch runs the `-noevolve` arms. A run counts only if it has a cost for
all ten releases (3.6 to 3.15); cumulative cost is summed within a run, then averaged over
runs. Sized for one ACM column (3.33 in), in the template's Linux Libertine.
"""

import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

HERE = Path(__file__).parent
DATA = HERE.parent / "evaluation/results/analysis_ablation.json"
VERSIONS = [f"3.{v}" for v in range(6, 16)]
# model prefix, name, (incremental colour: dark, from-scratch colour: light), from the ONS palette.
# Kimi and GLM sit close together at the bottom, so they get hues far apart.
MODELS = [("moonshotai.kimi-k2.5", "Kimi K2.5", ("#871a5b", "#f66068")),      # beetroot / coral pink
          ("zai.glm-5", "GLM 5", ("#206095", "#27a0cc")),                      # ocean / sky blue
          ("anthropic.claude-sonnet-5", "Sonnet 5", ("#05341a", "#a8bd3a"))]   # dark leaf / spring green
ARMS = [("final", "Incremental", "-", "o"), ("noevolve", "From scratch", (0, (3.5, 1.5)), "s")]
INK, GRID = "#000000", "#e3e3e3"


def load() -> tuple[dict, dict]:
    """(model, arm) -> mean cumulative cost per release, and -> number of runs."""
    costs: dict = defaultdict(dict)
    for key, value in json.loads(DATA.read_text()).items():
        run, version = key.rsplit("|", 1)
        if version in VERSIONS:
            costs[run][version] = value["cost"]
    cumulative: dict = defaultdict(list)
    for run, by_version in costs.items():
        m = re.fullmatch(r"(.+)-(final|noevolve)(?:-\d+)?", run)
        if not m or set(by_version) != set(VERSIONS):
            continue
        total, series = 0.0, []
        for v in VERSIONS:
            total += by_version[v]
            series.append(total)
        cumulative[(m[1], m[2])].append(series)
    means = {k: [st.mean(x) for x in zip(*runs)] for k, runs in cumulative.items()}
    return means, {k: len(runs) for k, runs in cumulative.items()}


def main() -> None:
    for style in ("R", "RB"):   # Linux Libertine (ACM's text font), regular and bold
        font_manager.fontManager.addfont(f"/usr/share/fonts/opentype/linux-libertine/LinLibertine_{style}.otf")
    means, _ = load()
    plt.rcParams.update({
        "font.family": "Linux Libertine O", "font.size": 8,
        "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
        "pdf.fonttype": 42, "axes.edgecolor": INK, "axes.labelcolor": INK,
        "xtick.color": INK, "ytick.color": INK,
    })
    fig, ax = plt.subplots(figsize=(3.33, 2.3))   # ACM column: 3.33 in
    x = range(len(VERSIONS))
    for prefix, _, colours in MODELS:
        for (arm, _, style, marker), colour in zip(ARMS, colours):
            ax.plot(x, means[(prefix, arm)], color=colour, linestyle=style, linewidth=1.4,
                    marker=marker, markersize=3.2, markeredgewidth=0, zorder=3)

    # the gap that matters: Sonnet at 3.15
    sonnet_inc = means[("anthropic.claude-sonnet-5", "final")][-1]
    sonnet_scr = means[("anthropic.claude-sonnet-5", "noevolve")][-1]
    xa = len(VERSIONS) - 1 + 0.4
    ax.annotate("", (xa, sonnet_scr), (xa, sonnet_inc),
                arrowprops=dict(arrowstyle="<->", color=INK, lw=0.7, shrinkA=1, shrinkB=1))
    ax.text(xa - 0.15, (sonnet_inc * sonnet_scr) ** 0.5, f"{sonnet_scr / sonnet_inc:.1f}×",
            ha="right", va="center", fontsize=8, color=INK, fontweight="bold")

    # log axis with doubling ticks; it stops at the top tick ($1,600, one doubling above the
    # highest mean) with an arrowhead, as does the x axis after 3.15
    ticks = [6.25, 12.5, 25, 50, 100, 200, 400, 800, 1600]
    low = min(min(v) for v in means.values())
    ax.set_yscale("log", base=2)
    ax.set_ylim(low / 1.15, ticks[-1] * 1.35)
    top = ticks[-1] * 1.3          # the arrowhead, just above the top tick label
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"\\${v:,g}"))
    ax.set_xlim(-0.3, len(VERSIONS) - 0.3)
    ax.set_xticks(list(x), VERSIONS)
    ax.set_xlabel("Python version", labelpad=2)
    ax.set_ylabel("Mean cumulative cost", labelpad=3)
    ax.grid(axis="y", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=2.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_linewidth(0.6)
    ax.spines["bottom"].set_linewidth(0.6)
    ax.spines["left"].set_bounds(ax.get_ylim()[0], top)
    ax.plot(0, top, marker="^", markersize=3.5, color=INK, transform=ax.get_yaxis_transform(),
            clip_on=False, zorder=4)
    ax.plot(1, 0, marker=">", markersize=3.5, color=INK, transform=ax.transAxes, clip_on=False, zorder=4)

    # legend above the plot, as a grid: row 1 the models (each with its incremental and
    # from-scratch swatch), row 2 the approaches, in the same columns
    swatch, gap = 0.055, 0.015
    # axes coordinates: the legend starts at 3.6 and ends before the x axis's arrow
    start = (0 - ax.get_xlim()[0]) / (ax.get_xlim()[1] - ax.get_xlim()[0])
    columns = (start, start + 0.376, start + 0.667)

    def entry(x0: float, y: float, styles: list[tuple], label: str) -> None:
        """Swatches then label; one swatch stretches to the width of two, so every label in a
        column starts at the same x."""
        width = (2 * swatch + gap - (len(styles) - 1) * gap) / len(styles)
        for j, (style, marker, colour) in enumerate(styles):
            a = x0 + j * (width + gap)
            ax.add_artist(Line2D([a, a + width], [y, y], transform=ax.transAxes, color=colour,
                                 linestyle=style, linewidth=1.4, clip_on=False))
            ax.add_artist(Line2D([a + width / 2], [y], transform=ax.transAxes, color=colour,
                                 marker=marker, markersize=3.2, markeredgewidth=0, clip_on=False))
        ax.text(x0 + 2 * swatch + gap + 0.02, y, label, transform=ax.transAxes,
                ha="left", va="center", fontsize=7.5, color=INK)

    for (_, name, colours), x0 in zip(MODELS, columns):
        entry(x0, 1.17, [(style, marker, c) for (_, _, style, marker), c in zip(ARMS, colours)], name)
    for (_, label, style, marker), colour, x0 in zip(ARMS, (INK, "#8c8c8c"), columns):
        entry(x0, 1.07, [(style, marker, colour)], label)

    out = HERE / "cost_rq2.pdf"
    fig.savefig(out, bbox_inches="tight", pad_inches=0.01)   # no white margin: fills \\columnwidth
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
