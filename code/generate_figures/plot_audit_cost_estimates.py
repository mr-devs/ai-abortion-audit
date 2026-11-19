"""
Purpose:
    Draw the figure of the estimated API cost of the full audit: how the cost
    grows with the number of cities sampled, for each provider and model tier.

Notes:
    The figure, audit_cost_estimates.png, has two rows.

    Top row (how cost changes with the sample size):
    - One panel per model tier. The x-axis is the number of cities drawn per
      state and size class (m); the number of cities this gives is printed
      under selected values. Each panel stacks the three providers, so the
      top of the stack is the cost of running all three providers' model of
      that tier. The three panels share one y-axis, so the tiers can be
      compared directly.
    - Cost grows in a straight line with the number of cities: every city
      adds the same 15 queries. The line bends slightly against m because
      some states run out of cities in a size class.
    - Dotted vertical lines mark the sample sizes under consideration
      (HIGHLIGHT_M), with the all-providers total printed at each.

    Bottom row (the sample sizes under consideration):
    - A table for each sample size, with one row
      per provider (and a row for all three) and one column per tier. Cells
      are shaded by cost, on a logarithmic scale, as costs span a factor of
      about 30.
    - Right: for each provider and tier, the cost of one city split into
      token charges and web search fees. Search fees are a fixed price per
      search, whatever the model, so they are most of the cost of the
      affordable models.

    Prices:
    - The figure uses the "announced" prices (PRICE_DATE): the rates that
      apply once the increases Google has announced are in effect. The report
      of code/analysis/estimate_audit_costs.py also lists the current prices.

    Colors come from a colorblind-safe palette (checked with a palette
    validator); every series is also named in a legend or label.

Input:
    - data/processed/costs/audit_cost_estimates.csv, written by
      code/analysis/estimate_audit_costs.py.

    Usage (from anywhere):
        uv run python code/generate_figures/plot_audit_cost_estimates.py

Output:
    - results/figures/costs/audit_cost_estimates.png

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write files without opening a window

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.ticker import FuncFormatter

from toolkit.city_sampling import COMPARED_SIZES

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
COSTS_PATH = Path("../../data/processed/costs/audit_cost_estimates.csv")
OUTPUT_PATH = Path("../../results/figures/costs/audit_cost_estimates.png")

PRICE_DATE = "announced"
HIGHLIGHT_M = COMPARED_SIZES  # the sample sizes under consideration (3, 5, 7)
X_TICKS = sorted({1, 10, 15, 20, *COMPARED_SIZES})

PROVIDERS = ["anthropic", "openai", "gemini"]  # stacked bottom to top
PROVIDER_LABELS = {"anthropic": "Anthropic", "openai": "OpenAI", "gemini": "Google"}
PROVIDER_COLORS = {"anthropic": "#eb6834", "openai": "#1baf7a", "gemini": "#2a78d6"}
TIERS = ["affordable", "workhorse", "most_powerful"]
TIER_LABELS = {
    "affordable": "Affordable",
    "workhorse": "Workhorse",
    "most_powerful": "Most powerful",
}
PART_COLORS = {"token_cost": "#6250d6", "search_cost": "#eda100"}
PART_LABELS = {"token_cost": "Tokens", "search_cost": "Web search fees"}
# One hue, light to dark, for the cost tables
TABLE_COLORMAP = LinearSegmentedColormap.from_list(
    "cost", ["#cde2fb", "#6da7ec", "#256abf", "#0d366b"]
)
DARK_CELL_FROM = 0.55  # shade (0 to 1) above which cell text is white

REFERENCE_COLOR = "#6f6e68"
GRID_COLOR = "#e1e0d9"
TEXT_COLOR = "#3d3d3a"
DPI = 300

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": REFERENCE_COLOR,
        "axes.labelcolor": TEXT_COLOR,
        "xtick.color": TEXT_COLOR,
        "ytick.color": TEXT_COLOR,
        "text.color": TEXT_COLOR,
        "axes.grid": True,
        "grid.color": GRID_COLOR,
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "savefig.facecolor": "white",
    }
)


def dollars(value, _position=None):
    """
    Format an amount in whole dollars (e.g. $1,234).

    Parameters
    ----------
    value : float
        The amount, in dollars.

    Returns
    -------
    str
        The formatted label.
    """
    return f"${value:,.0f}"


def model_names(costs, tier):
    """
    Return the three model names of a tier, in provider order.

    Parameters
    ----------
    costs : pandas.DataFrame
        The audit cost table.
    tier : str
        The tier.

    Returns
    -------
    str
        The model IDs joined by commas.
    """
    models = costs[costs["tier"] == tier].drop_duplicates("provider")
    models = models.set_index("provider")["model"]
    return ", ".join(models[provider] for provider in PROVIDERS)


def plot_tier_panel(ax, costs, tier):
    """
    Draw one tier's cost against the sample size, stacked by provider.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    costs : pandas.DataFrame
        The audit cost table, for one price date.
    tier : str
        The tier to draw.
    """
    wide = costs[costs["tier"] == tier].pivot(
        index="m_per_cell", columns="provider", values="total_cost"
    )[PROVIDERS]
    ax.stackplot(
        wide.index,
        [wide[provider] for provider in PROVIDERS],
        colors=[PROVIDER_COLORS[provider] for provider in PROVIDERS],
        labels=[PROVIDER_LABELS[provider] for provider in PROVIDERS],
        edgecolor="white",
        linewidth=0.8,
    )
    total = wide.sum(axis=1)
    for m in HIGHLIGHT_M:
        ax.axvline(m, color=TEXT_COLOR, linewidth=0.9, linestyle=":")
    # Print the all-providers total at each highlighted sample size.
    ax.annotate(
        "\n".join(f"m = {m}: {dollars(total[m])}" for m in HIGHLIGHT_M),
        # Point at the largest highlighted size, with the text to its right,
        # clear of the dotted lines.
        xy=(HIGHLIGHT_M[-1], total[HIGHLIGHT_M[-1]]),
        xytext=(HIGHLIGHT_M[-1] + 1.2, total.max() * 0.62 + 6500),
        fontsize=8.5,
        fontweight="bold",
        arrowprops={"arrowstyle": "-", "color": TEXT_COLOR, "linewidth": 0.7},
    )
    ax.set_title(f"{TIER_LABELS[tier]}\n{model_names(costs, tier)}", fontsize=9.5)

    n_cities = costs.drop_duplicates("m_per_cell").set_index("m_per_cell")["n_cities"]
    ax.set_xticks(X_TICKS)
    ax.set_xticklabels([f"{m}\n{n_cities[m]:,}" for m in X_TICKS], fontsize=8)
    ax.set_xlim(1, 20)
    ax.set_xlabel("Cities per state and size class (m)\nand total cities in the sample")
    ax.yaxis.set_major_formatter(FuncFormatter(dollars))


def plot_cost_table(ax, costs, m, color_range):
    """
    Draw the table of costs by provider and tier for one sample size.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    costs : pandas.DataFrame
        The audit cost table, for one price date.
    m : int
        Cities per state and size class.
    color_range : tuple of float
        (lowest, highest) cost of the shared color scale.
    """
    rows = costs[costs["m_per_cell"] == m]
    table = rows.pivot(index="provider", columns="tier", values="total_cost")
    table = table.reindex(index=PROVIDERS, columns=TIERS)
    table.loc["all"] = table.sum()

    norm = LogNorm(vmin=color_range[0], vmax=color_range[1])
    ax.imshow(table.to_numpy(), cmap=TABLE_COLORMAP, norm=norm, aspect="auto")
    for row in range(table.shape[0]):
        for column in range(table.shape[1]):
            value = table.iat[row, column]
            ax.text(
                column,
                row,
                dollars(value),
                ha="center",
                va="center",
                fontsize=10.5,
                fontweight="bold" if row == table.shape[0] - 1 else "normal",
                color="white" if norm(value) > DARK_CELL_FROM else TEXT_COLOR,
            )
    # A white rule sets the "all three" row apart from the providers.
    ax.axhline(len(PROVIDERS) - 0.5, color="white", linewidth=3)
    ax.set_xticks(range(len(TIERS)))
    ax.set_xticklabels([TIER_LABELS[tier] for tier in TIERS])
    ax.set_yticks(range(len(PROVIDERS) + 1))
    ax.set_yticklabels(
        [PROVIDER_LABELS[provider] for provider in PROVIDERS] + ["All three"]
    )
    ax.tick_params(length=0)
    ax.xaxis.tick_top()
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    n_cities = rows["n_cities"].iloc[0]
    n_queries = rows["n_queries"].iloc[0]
    ax.set_title(
        f"m = {m}: {n_cities:,} cities,\n{n_queries:,} queries per model",
        pad=22,
    )


def plot_cost_parts(ax, costs):
    """
    Draw the cost of one city, split into tokens and search fees.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    costs : pandas.DataFrame
        The audit cost table, for one price date.
    """
    # The split is per city, so any one sample size gives it; the queries
    # sent once are a negligible share.
    rows = costs[costs["m_per_cell"] == HIGHLIGHT_M[0]].set_index(["tier", "provider"])
    labels, positions = [], []
    position = 0
    for tier in TIERS:
        for provider in PROVIDERS:
            row = rows.loc[(tier, provider)]
            scale = row["cost_per_city"] / row["total_cost"]
            left = 0
            for part in PART_COLORS:
                width = row[part] * scale
                ax.barh(
                    position,
                    width,
                    left=left,
                    height=0.7,
                    color=PART_COLORS[part],
                    edgecolor="white",
                    linewidth=0.8,
                    label=PART_LABELS[part] if position == 0 else None,
                )
                left += width
            ax.text(left + 0.08, position, f"${left:.2f}", va="center", fontsize=8)
            labels.append(f"{PROVIDER_LABELS[provider]}, {TIER_LABELS[tier].lower()}")
            positions.append(position)
            position += 1
        position += 0.6  # a gap between tiers
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, rows["cost_per_city"].max() * 1.15)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"${v:.0f}"))
    ax.set_xlabel("Cost of one city (15 queries)")
    ax.set_title("What one city costs, and why")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.legend(frameon=False, loc="center right")


def main():
    """
    Draw the figure.
    """
    costs = pd.read_csv(COSTS_PATH)
    costs = costs[costs["price_date"] == PRICE_DATE]
    # The date these prices are in effect, written by the cost script.
    priced = pd.Timestamp(costs["priced_as_of"].iloc[0])
    priced_as_of = f"{priced:%B} {priced.day}, {priced.year}"

    fig = plt.figure(figsize=(17, 10))
    top_grid = fig.add_gridspec(
        1, 3, left=0.06, right=0.985, top=0.83, bottom=0.55, wspace=0.08
    )
    bottom_grid = fig.add_gridspec(
        1, 4, left=0.06, right=0.985, top=0.37, bottom=0.115, wspace=0.5
    )

    top = [fig.add_subplot(top_grid[0, 0])]
    top += [fig.add_subplot(top_grid[0, i], sharey=top[0]) for i in (1, 2)]
    for ax, tier in zip(top, TIERS):
        plot_tier_panel(ax, costs, tier)
    top[0].set_ylabel("Estimated cost (US dollars)")
    for ax in top[1:]:
        ax.tick_params(labelleft=False)
    handles, labels = top[0].get_legend_handles_labels()
    # List the providers in the order they are stacked, top first.
    fig.legend(
        handles[::-1],
        labels[::-1],
        loc="upper center",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.5, 0.935),
    )
    fig.text(
        0.012,
        0.985,
        "A. Estimated API cost of the full audit, by number of cities sampled",
        fontsize=12,
        fontweight="bold",
        va="top",
    )
    fig.text(
        0.012,
        0.958,
        "Each panel stacks the three providers' model of one tier. Every city "
        "gets 15 queries per model (3 intents x [location, 2 ages, 2 stages]).",
        fontsize=9,
        va="top",
        color=REFERENCE_COLOR,
    )

    highlighted = costs[costs["m_per_cell"].isin(HIGHLIGHT_M)]
    all_three = highlighted.groupby(["m_per_cell", "tier"])["total_cost"].sum()
    color_range = (highlighted["total_cost"].min(), all_three.max())
    for index, m in enumerate(HIGHLIGHT_M):
        plot_cost_table(fig.add_subplot(bottom_grid[0, index]), costs, m, color_range)
    plot_cost_parts(fig.add_subplot(bottom_grid[0, len(HIGHLIGHT_M)]), costs)
    fig.text(
        0.012,
        0.46,
        "B. The sample sizes under consideration, and what drives the cost",
        fontsize=12,
        fontweight="bold",
        va="top",
    )
    fig.text(
        0.5,
        0.012,
        "API fees only, at standard rates, including Google's announced price "
        f"increases (in effect from {priced_as_of}). Token and search counts "
        "are from the pilot's workhorse models;\nthe other tiers assume the "
        "same counts at their own prices, so they are rougher estimates.",
        ha="center",
        fontsize=8,
        color=REFERENCE_COLOR,
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=DPI)
    plt.close(fig)
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
