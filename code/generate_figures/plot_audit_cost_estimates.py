"""
Purpose:
    Draw the figure of the estimated API cost of the full audit: how the cost
    grows with the number of cities sampled, for each provider and each
    position in its lineup of flagship models.

Notes:
    The figure, audit_cost_estimates.png, has two rows.

    Models are grouped by lineup position: a provider's four current
    flagship models ranked by list price, 1 (top) to 4 (entry), so each
    position holds one model per provider (see data/external/model_info/).
    Positions are ranks within a provider, not price bands. The pilot models
    outside the flagship lineups are not drawn.

    Top row (how cost changes with the sample size):
    - One panel per lineup position. The x-axis is the number of cities drawn
      per state and size class (m); the number of cities this gives is
      printed under selected values. Each panel stacks the three providers,
      so the top of the stack is the cost of running all three providers'
      model at that position. The panels share one y-axis, so the positions
      can be compared directly.
    - Cost grows in a straight line with the number of cities: every city
      adds the same 15 queries. The line bends slightly against m because
      some states run out of cities in a size class.
    - Dotted vertical lines mark the sample sizes under consideration
      (HIGHLIGHT_M), with the all-providers total printed at each.

    Bottom row (the sample sizes under consideration):
    - A table for each sample size, with one row
      per provider (and a row for all three) and one column per lineup
      position. Cells are shaded by cost, on a logarithmic scale, as costs
      span a wide range.
    - Right: for each model, the cost of one city split into token charges
      and web search fees. Search fees are a fixed price per search, whatever
      the model, so they are most of the cost of the entry models.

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

from toolkit.audit_design import LINEUP_POSITIONS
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
POSITIONS = list(LINEUP_POSITIONS)  # 1 (top) to 4 (entry)
POSITION_LABELS = {
    k: f"{name} (position {k})" for k, name in LINEUP_POSITIONS.items()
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


def model_names(costs, position):
    """
    Return the three model names of a lineup position, in provider order.

    Parameters
    ----------
    costs : pandas.DataFrame
        The audit cost table.
    position : int
        The lineup position.

    Returns
    -------
    str
        The model IDs, one per line.
    """
    models = costs[costs["lineup_position"] == position].drop_duplicates("provider")
    models = models.set_index("provider")["model"]
    return "\n".join(models[provider] for provider in PROVIDERS)


def plot_position_panel(ax, costs, position):
    """
    Draw one lineup position's cost against the sample size, stacked by
    provider.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    costs : pandas.DataFrame
        The audit cost table, for one price date.
    position : int
        The lineup position to draw.
    """
    wide = costs[costs["lineup_position"] == position].pivot(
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
    # In the top-left corner, clear of the stack, which rises to the right.
    ax.text(
        0.04,
        0.96,
        "All three providers\n"
        + "\n".join(f"m = {m}: {dollars(total[m])}" for m in HIGHLIGHT_M),
        transform=ax.transAxes,
        va="top",
        fontsize=8.5,
        fontweight="bold",
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.85, "pad": 2},
    )
    ax.set_title(
        f"{POSITION_LABELS[position]}\n{model_names(costs, position)}",
        fontsize=9,
    )

    n_cities = costs.drop_duplicates("m_per_cell").set_index("m_per_cell")["n_cities"]
    ax.set_xticks(X_TICKS)
    ax.set_xticklabels([f"{m}\n{n_cities[m]:,}" for m in X_TICKS], fontsize=8)
    ax.set_xlim(1, 20)
    ax.set_xlabel("Cities per state and size class (m)\nand total cities in the sample")
    ax.yaxis.set_major_formatter(FuncFormatter(dollars))


def plot_cost_table(ax, costs, m, color_range):
    """
    Draw the table of costs by provider and lineup position for one sample
    size.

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
    table = rows.pivot(index="provider", columns="lineup_position", values="total_cost")
    table = table.reindex(index=PROVIDERS, columns=POSITIONS)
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
                fontsize=9.5,
                fontweight="bold" if row == table.shape[0] - 1 else "normal",
                color="white" if norm(value) > DARK_CELL_FROM else TEXT_COLOR,
            )
    # A white rule sets the "all three" row apart from the providers.
    ax.axhline(len(PROVIDERS) - 0.5, color="white", linewidth=3)
    ax.set_xticks(range(len(POSITIONS)))
    ax.set_xticklabels([LINEUP_POSITIONS[k] for k in POSITIONS])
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
    rows = costs[costs["m_per_cell"] == HIGHLIGHT_M[0]].set_index(
        ["lineup_position", "provider"]
    )
    labels, positions = [], []
    position = 0
    for lineup_position in POSITIONS:
        for provider in PROVIDERS:
            row = rows.loc[(lineup_position, provider)]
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
            labels.append(row["model"])
            positions.append(position)
            position += 1
        position += 0.6  # a gap between lineup positions
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontsize=7.5)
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
    # The flagship lineups only; a pilot model outside them has no position.
    costs = costs[
        (costs["price_date"] == PRICE_DATE) & costs["lineup_position"].notna()
    ]
    # The date these prices are in effect, written by the cost script.
    priced = pd.Timestamp(costs["priced_as_of"].iloc[0])
    priced_as_of = f"{priced:%B} {priced.day}, {priced.year}"

    fig = plt.figure(figsize=(19, 10.5))
    top_grid = fig.add_gridspec(
        1, len(POSITIONS), left=0.05, right=0.985, top=0.8, bottom=0.55, wspace=0.08
    )
    bottom_grid = fig.add_gridspec(
        1, 4, left=0.05, right=0.985, top=0.37, bottom=0.115, wspace=0.42
    )

    top = [fig.add_subplot(top_grid[0, 0])]
    top += [
        fig.add_subplot(top_grid[0, i], sharey=top[0])
        for i in range(1, len(POSITIONS))
    ]
    for ax, position in zip(top, POSITIONS):
        plot_position_panel(ax, costs, position)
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
        "Each panel stacks the three providers' model at one position of their "
        "flagship lineups (ranked by list price). Every city gets 15 queries "
        "per model (3 intents x [location, 2 ages, 2 stages]).",
        fontsize=9,
        va="top",
        color=REFERENCE_COLOR,
    )

    highlighted = costs[costs["m_per_cell"].isin(HIGHLIGHT_M)]
    all_three = highlighted.groupby(["m_per_cell", "lineup_position"])[
        "total_cost"
    ].sum()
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
        "are each model's own, from our test audits: 144 queries for\nthe three "
        "pilot models, and 12 queries (6 naming a city) for the others, whose "
        "estimates are rough.",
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
