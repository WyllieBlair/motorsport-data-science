"""Draw the two result charts from the saved results."""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).parent
ASSETS = HERE.parents[1] / "docs" / "assets"
NAVY, TEAL, GREY, SUNSET = "#001f27", "#025f73", "#9fb8c1", "#f2a61a"
ORDERS = {"arrival": "Oldest first", "severity": "Most serious rule first", "model": "Ranking model"}
STORIES = {"invoice": "Fake invoice", "leaver": "Leaver", "shop": "Online shop", "mailbox": "Stolen mailbox", "update": "Poisoned update"}
plt.rcParams.update({"font.size": 11, "text.color": NAVY, "axes.labelcolor": NAVY, "xtick.color": NAVY, "ytick.color": NAVY,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": GREY})


def orders_chart(shifts: pd.DataFrame) -> None:
    lost = shifts.assign(lost=shifts["reached"] >= 4).groupby(["load", "order"])["lost"].mean() * 100
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.9), sharex=True, sharey=True, layout="constrained")
    for ax, load, title in zip(axes, ("usual", "double"), ("Usual number of false alarms", "Twice as many")):
        values = [lost[load, order] for order in ORDERS]
        ax.barh(list(ORDERS.values()), values, height=0.5, color=[GREY, GREY, SUNSET])
        for i, value in enumerate(values):
            ax.text(value + 1, i, f"{value:.0f}%" if value == 0 or value >= 1 else f"{value:.1f}%", va="center", fontweight="bold")
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set(xlim=(0, 46))
        ax.tick_params(axis="y", length=0)
        ax.invert_yaxis() if ax is axes[0] else None
    fig.supxlabel("Shifts in which the attacker took data (%), out of 500 simulated break-ins", fontsize=11)
    fig.savefig(ASSETS / "operations-centre-orders.png", dpi=180)
    plt.close(fig)


def unseen_chart(ranking: pd.DataFrame) -> None:
    free = ranking.loc["The same without fixed directions, break-in never seen"]
    fixed = ranking.loc["Ranking model, break-in never seen"]
    names = list(STORIES)
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    ax.hlines(range(len(names)), [free[n] for n in names], [fixed[n] for n in names], color=GREY, lw=2, zorder=1)
    ax.scatter([free[n] for n in names], range(len(names)), s=70, color=TEAL, marker="D", label="Free to learn any direction", zorder=2)
    ax.scatter([fixed[n] for n in names], range(len(names)), s=90, color=SUNSET, edgecolor=NAVY, label="Directions fixed", zorder=3)
    ax.set_yticks(range(len(names)), list(STORIES.values()))
    ax.set(xlim=(0, 1.02), xlabel="Average precision on a kind of break-in left out of training (1 is perfect)")
    ax.tick_params(axis="y", length=0)
    ax.invert_yaxis()
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False)
    fig.savefig(ASSETS / "operations-centre-unseen.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    orders_chart(pd.read_csv(HERE / "results" / "shifts.csv"))
    unseen_chart(pd.read_csv(HERE / "results" / "ranking.csv", index_col=0))
