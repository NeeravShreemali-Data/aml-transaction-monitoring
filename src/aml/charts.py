"""Charts for the README, drawn from the output tables.

    python -m src.aml.charts
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .config import OUT_DIR, ROOT

IMG = ROOT / "images"
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
# Validated categorical slots 1-3 (blue, orange, aqua), in fixed order.
COLORS = {
    "Gradient boosting score (behaviour)": "#257de0",
    "Tuned rules": "#f47230",
    "Gradient boosting score (behaviour without conversions)": "#00b894",
}
SHORT = {
    "Gradient boosting score (behaviour)": "Risk score",
    "Tuned rules": "Tuned rules",
    "Gradient boosting score (behaviour without conversions)": "Risk score, no conversion signal",
}


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def capacity_chart():
    comp = pd.read_csv(OUT_DIR / "capacity_comparison.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    panels = [("precision", "Share of alerts that are laundering"),
              ("txn_coverage", "Share of laundering transactions reached")]
    for ax, (col, title) in zip(axes, panels):
        ends = []
        for method, color in COLORS.items():
            d = comp[comp.method == method].sort_values("capacity_per_day")
            ax.plot(d.capacity_per_day, d[col] * 100, color=color, linewidth=2,
                    marker="o", markersize=6)
            last = d.iloc[-1]
            ends.append([last[col] * 100, last.capacity_per_day])
        # Spread end labels that would overlap (at least 3.5 points apart).
        ends.sort()
        ymax = comp[comp.method.isin(COLORS)][col].max() * 100
        placed = []
        for y, x in ends:
            ly = y if not placed else max(y, placed[-1] + ymax * 0.06)
            placed.append(ly)
            ax.annotate(f"{y:.0f}%", (x, y), xytext=(x * 1.07, ly), textcoords="data",
                        va="center", fontsize=9, color=TEXT)
        ax.set_xscale("log")
        ax.set_xticks([100, 250, 500, 1000])
        ax.set_xticklabels(["100", "250", "500", "1,000"])
        ax.set_xlim(85, 1300)
        ax.set_ylim(0, None)
        ax.set_xlabel("Alerts the team reviews per day", color=MUTED, fontsize=9)
        ax.set_title(title + " (%)", loc="left", fontsize=10, color=TEXT)
        style(ax)
    handles = [plt.Line2D([], [], color=c, linewidth=2, marker="o") for c in COLORS.values()]
    fig.legend(handles, [SHORT[m] for m in COLORS], loc="lower center", ncol=3,
               frameon=False, fontsize=9, labelcolor=TEXT)
    start = comp[comp.capacity_per_day.isna()].iloc[0]
    fig.suptitle("At every team capacity, the risk score finds more laundering than the tuned rules",
                 x=0.01, ha="left", fontsize=12, color=TEXT, fontweight="bold")
    fig.text(0.01, 0.885,
             f"Held-out days 6-10 Sep 2022, synthetic data. For comparison, the starting rules raise "
             f"{start.alerts_per_day:,.0f} alerts a day and {start.precision * 100:.1f}% of them are laundering.",
             fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0.07, 1, 0.86))
    fig.savefig(IMG / "capacity_comparison.png", dpi=150)
    plt.close(fig)


def rule_chart():
    g = pd.read_csv(OUT_DIR / "rule_grid_test.csv").dropna(subset=["precision"])
    names = {"R1_STRUCTURING": "Structuring", "R2_FAN_OUT": "Fan-out", "R3_FAN_IN": "Fan-in",
             "R4_PASS_THROUGH": "Pass-through", "R5_RETURN_FLOW": "Return flow",
             "R6_CONVERT_THEN_PAY": "Convert, then pay"}
    fig, axes = plt.subplots(2, 3, figsize=(11, 6), sharey=True)
    for ax, (rule, label) in zip(axes.flat, names.items()):
        d = g[g.rule == rule].sort_values("alerts_per_day")
        ax.plot(d.alerts_per_day, d.precision * 100, color="#257de0", linewidth=2, marker="o",
                markersize=6)
        for r, ha in ((d.iloc[0], "right"), (d.iloc[-1], "left")):
            ax.annotate(f"{r.threshold:,g}", (r.alerts_per_day, r.precision * 100), xytext=(0, 8),
                        textcoords="offset points", ha=ha, fontsize=8, color=MUTED)
        ax.set_xscale("log")
        ax.set_xlim(1, 10000)
        ax.set_xticks([1, 10, 100, 1000, 10000])
        ax.set_xticklabels(["1", "10", "100", "1,000", "10,000"])
        ax.set_ylim(0, 105)
        ax.set_title(label, loc="left", fontsize=10, color=TEXT)
        style(ax)
    for ax in axes[1]:
        ax.set_xlabel("Alerts per day (log scale)", color=MUTED, fontsize=9)
    for ax in axes[:, 0]:
        ax.set_ylabel("Alerts that are laundering (%)", color=MUTED, fontsize=9)
    broad = g[g.alerts_per_day >= 100]
    best = broad.loc[broad.precision.idxmax()]
    fig.suptitle(f"No single rule is both precise and broad: above 100 alerts a day, the best setting "
                 f"is {best.precision * 100:.0f}% laundering",
                 x=0.01, ha="left", fontsize=12, color=TEXT, fontweight="bold")
    fig.text(0.01, 0.01, "Each point is one threshold setting; the strictest and loosest are labelled. Held-out days "
             "6-10 Sep 2022. Convert, then pay: threshold is the day's outgoing US dollars.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(IMG / "rule_tradeoffs.png", dpi=150)
    plt.close(fig)


def typology_chart():
    t = pd.read_csv(OUT_DIR / "typology_coverage_500.csv")
    t = t.sort_values("Gradient boosting (behaviour)")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    y = range(len(t))
    h = 0.38
    ax.barh([i + h / 2 for i in y], t["Gradient boosting (behaviour)"] * 100, height=h - 0.04,
            color="#257de0", label="Risk score")
    ax.barh([i - h / 2 for i in y], t["Tuned rules"] * 100, height=h - 0.04,
            color="#f47230", label="Tuned rules")
    ax.set_yticks(list(y))
    ax.set_yticklabels([f"{a.title()} ({n:,})" for a, n in zip(t.typology, t.laundering_txns)],
                       fontsize=9, color=TEXT)
    ax.set_xlabel("Laundering transactions reached (%)", color=MUTED, fontsize=9)
    ax.set_title("Laundering reached by pattern, at 500 alerts a day", loc="left", fontsize=11,
                 color=TEXT, fontweight="bold")
    style(ax)
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    fig.text(0.01, 0.01, "Number of laundering transactions in each pattern in brackets; held-out days 6-10 Sep 2022.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(IMG / "typology_coverage.png", dpi=150)
    plt.close(fig)


def main() -> None:
    IMG.mkdir(exist_ok=True)
    capacity_chart()
    rule_chart()
    typology_chart()
    print("charts written to", IMG)


if __name__ == "__main__":
    main()
