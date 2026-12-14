#!/usr/bin/env python3
"""Plot the reported paired AUC scores without rerunning acquisitions.

Input: a CSV file supplied by the user, with scenario, repetition, C, R and N columns.
Output: the PDF path supplied by the user.
Each dot is one recorded pair; its vertical displacement only avoids overlap.
"""

import argparse
import csv
from decimal import Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CSV containing paired AUC scores")
    parser.add_argument("output", type=Path, help="destination PDF")
    args = parser.parse_args()
    source = args.input
    output = args.output
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    organizations = ("F1", "F2", "F3", "F4")
    assert len(rows) == 32
    assert all(
        {int(r["repetition"]) for r in rows if r["scenario"] == org}
        == set(range(1, 9))
        for org in organizations
    )

    def diff(row, baseline):
        return Decimal(row["C"]) - Decimal(row[baseline])

    for baseline, expected in [("R", (27, 0, 5)), ("N", (15, 6, 11))]:
        differences = [diff(row, baseline) for row in rows]
        observed = (
            sum(d > 0 for d in differences),
            sum(d == 0 for d in differences),
            sum(d < 0 for d in differences),
        )
        assert observed == expected, (baseline, observed)

    assert sum(diff(row, "R") for row in rows) / 32 == Decimal("0.775")
    assert sum(diff(row, "N") for row in rows) / 32 == Decimal("0")

    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.size": 10,
            "axes.labelsize": 10,
            "axes.titlesize": 10.5,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9.5,
            "pdf.fonttype": 42,
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.55), sharey=True)
    offsets = [(i - 3.5) * 0.15 for i in range(8)]
    positions = [i * 1.5 for i in range(4)]
    for ax, baseline, title in zip(
        axes, ("R", "N"), ("CAD − Playbook", "CAD − Nominal")
    ):
        ax.axvline(0, color="#555555", linewidth=0.8, zorder=0)
        for yi, org in zip(positions, organizations):
            group = sorted(
                (r for r in rows if r["scenario"] == org),
                key=lambda r: int(r["repetition"]),
            )
            values = [diff(row, baseline) for row in group]
            ax.scatter(
                [float(x) for x in values],
                [yi + delta for delta in offsets],
                s=8,
                color="#24547c",
                alpha=0.85,
                edgecolors="none",
                zorder=2,
            )
            ax.scatter(
                float(sum(values) / len(values)),
                yi - 0.75,
                marker="D",
                s=28,
                color="#a52b23",
                edgecolors="white",
                linewidths=0.45,
                zorder=3,
            )
        ax.set_title(title, pad=5)
        ax.set_xlim(-1.4, 2.0)
        ax.set_xticks([-1, 0, 1, 2])
        ax.grid(axis="x", color="#dedede", linewidth=0.5)
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel("AUC difference (distinct facts)")
    axes[0].set_yticks(positions, organizations)
    axes[0].set_ylim(-0.9, 5.25)
    axes[0].set_ylabel("Organization")
    axes[0].invert_yaxis()
    handles = [
        Line2D([], [], marker="o", color="#24547c", linestyle="none", markersize=4.5, label="Paired repetition"),
        Line2D([], [], marker="D", color="#a52b23", linestyle="none", markersize=5.5, label="Organization mean"),
    ]
    fig.legend(handles=handles, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.02), fontsize=9)
    fig.subplots_adjust(left=0.085, right=0.99, bottom=0.21, top=0.77, wspace=0.15)
    fig.savefig(output, metadata={"Creator": "matplotlib", "Title": "Paired AUC differences"})
    plt.close(fig)
    print(f"Wrote {output} from {source}: 32 pairs, two comparisons")


if __name__ == "__main__":
    main()
