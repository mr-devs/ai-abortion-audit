"""
Purpose:
    Draw the figures that present the size-stratified city sample at the
    sample sizes under consideration (3, 5, and 7 cities per state and size
    class): a map of the study's sample, a decision table, the coverage of
    each variable, the groups the analysis will compare, and cost against
    precision.

Notes:
    The sample takes m cities at random from each of three population size
    classes in every state. The study's sample is m = HEADLINE_SIZE (5); the
    figures set it beside the other COMPARED_SIZES (3 and 7). The three
    samples are nested: each larger one holds every city of the smaller.

    Figure 1, sample_map.png:
    - One dot per city of the study's sample at its Census internal point,
      colored (and sized) by population size class.
    - States with a total abortion ban are shaded. Within them, the band
      within NEAR_MILES (40) straight-line miles of a friendly state's border
      is tinted; 40 miles is our rough "one hour's drive". The band is each
      friendly state's outline widened by 40 miles and clipped to the ban
      state, measured in the Conus Albers projection (EPSG:5070); the
      distances in the data are geodesic, so the band's edge is approximate.
    - A friendly state shares a land border with the ban state, has no total
      ban, and is not rated "most restrictive" by Guttmacher
      (toolkit.state_policy).
    - Alaska and Hawaii are drawn in their own panels, each at its own scale.

    Figure 2, sample_size_decision_table.png:
    - The decision table of code/analysis/summarize_sample_sizes.py, drawn as
      a figure: size, cost, coverage, and precision, with one column per
      sample size. The study's sample size is shaded.

    Figure 3, sample_coverage.png:
    - One panel per variable. For each range of the variable, three bars give
      the number of sampled cities at m = 3, 5, and 7 (light to dark), with
      the count printed above each bar.
    - The distance panel covers cities in total-ban states only.

    Figure 4, sample_comparison_groups.png:
    - Two tables of sampled cities: by the state's Guttmacher policy category
      and size class, and, for total-ban states, by nearness to a friendly
      state and size class. Each cell gives the count at m = 3 / 5 / 7, with
      the study's sample size in bold. Cells are shaded by that count.

    Figure 5, sample_cost_vs_precision.png:
    - What a larger sample buys. The x-axis is the estimated API cost of
      sending every query to each of the three providers' top model (lineup
      position 1: its highest-priced flagship model; set by COST_GROUP); the
      y-axis
      is the margin of error of a national estimate from the weighted sample,
      as a share of the true value (see summarize_sample_sizes.py). Each line
      is one estimate, traced over sample sizes 1 to 20; the three sample
      sizes under consideration are marked.
    - Margins fall quickly at first and slowly later: halving a margin takes
      roughly four times the sample.

    Colors come from a colorblind-safe palette (checked with a palette
    validator); every series is also named in a legend or label.

Input:
    - data/processed/census/stratified_city_sample.csv, written by
      code/cleaning/sample_cities_stratified.py.
    - data/processed/census/sample_coverage_bins.csv and
      sample_comparison_groups.csv, written by
      code/analysis/compute_sample_coverage.py.
    - data/processed/census/sample_size_summary.csv and
      sample_cost_precision.csv, written by
      code/analysis/summarize_sample_sizes.py.
    - data/raw/census/boundaries/cb_2025_us_state_500k_<timestamp>.parquet
      (newest), written by code/data_collection/download_census_boundaries.py.
    - data/processed/guttmacher/guttmacher_state_categories.csv and
      data/processed/census/state_neighbors.csv.

    Usage (from anywhere):
        uv run python code/generate_figures/plot_sample_coverage.py

Output:
    - results/figures/sample_coverage/sample_map.png
    - results/figures/sample_coverage/sample_size_decision_table.png
    - results/figures/sample_coverage/sample_coverage.png
    - results/figures/sample_coverage/sample_comparison_groups.png
    - results/figures/sample_coverage/sample_cost_vs_precision.png

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write files without opening a window

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, to_hex
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import FuncFormatter, PercentFormatter

from toolkit.city_sampling import (
    COMPARED_SIZES,
    HEADLINE_SIZE,
    N_DRAWS,
    SIZE_CLASSES,
    sizes_in_words,
)
from toolkit.state_policy import NEAR_MILES, friendly_neighbors, load_state_policy
from toolkit.utils import KM_PER_MILE, latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
CENSUS_DIR = Path("../../data/processed/census")
NEIGHBORS_PATH = CENSUS_DIR / "state_neighbors.csv"
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
BOUNDARIES_DIR = Path("../../data/raw/census/boundaries")
OUTPUT_DIR = Path("../../results/figures/sample_coverage")


# Figure 5: the group of models (one per provider) whose cost is on the x-axis,
# and how to name it. The group must be a cost_<group> column of
# sample_cost_precision.csv; position_1 is each provider's top flagship model.
COST_GROUP = "position_1"
COST_GROUP_LABEL = "top"

# Map projections: the contiguous states, Alaska, and Hawaii
BOUNDARY_CRS = "EPSG:4269"  # NAD83, the CRS of the Census files
CONUS_CRS = "EPSG:5070"  # Conus Albers, meters
ALASKA_CRS = "EPSG:3338"  # Alaska Albers, meters
HAWAII_CRS = "+proj=aea +lat_1=8 +lat_2=18 +lat_0=13 +lon_0=-157 +datum=NAD83"
SIMPLIFY_METERS = 1_000  # smooths outlines before widening them; speeds drawing

# Style
CLASS_COLORS = {"small": "#eb6834", "medium": "#1baf7a", "large": "#2a78d6"}
CLASS_LABELS = {
    "small": "Small (under 2,500 people)",
    "medium": "Medium (2,500 to 49,999)",
    "large": "Large (50,000 or more)",
}
CLASS_DOT_SIZES = {"small": 9, "medium": 14, "large": 22}
STATE_COLOR = "#f1f0ea"
BAN_STATE_COLOR = "#cfcdc3"
NEAR_BAND_COLOR = "#eda100"
# One hue, light to dark, for the compared sample sizes (smallest to largest).
# The ramp is sampled at evenly spaced points, so it serves any number of
# sizes; with three sizes the colors are exactly its three stops.
SIZE_RAMP = LinearSegmentedColormap.from_list(
    "sizes", ["#86b6ef", "#3987e5", "#104281"]
)
SIZE_COLORS = {
    m: to_hex(SIZE_RAMP(position))
    for m, position in zip(COMPARED_SIZES, np.linspace(0, 1, len(COMPARED_SIZES)))
}
TABLE_COLORMAP = LinearSegmentedColormap.from_list(
    "count", ["#e6f0fd", "#9ec5f4", "#3987e5", "#184f95"]
)
DARK_CELL_FROM = 0.6  # shade (0 to 1) above which cell text is white
HIGHLIGHT_COLOR = "#e6f0fd"  # background of the study's sample size
SECTION_COLOR = "#f1f0ea"
# Figure 5: one color per national estimate, in the order of the table
ESTIMATE_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#6250d6"]
REFERENCE_COLOR = "#6f6e68"
GRID_COLOR = "#e1e0d9"
TEXT_COLOR = "#3d3d3a"
DPI = 300

VARIABLE_TITLES = {
    "population": "Population (2025)",
    "density": "Density (people per square mile)",
    "income": "Median household income",
    "distance": "Distance to a friendly state (cities in total-ban states)",
}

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


def escape_dollars(text):
    """
    Escape dollar signs, which matplotlib would read as math markup.

    Parameters
    ----------
    text : str
        Text to draw.

    Returns
    -------
    str
        The text with each "$" written as a literal dollar sign.
    """
    return text.replace("$", r"\$")


def near_bands(states, policy):
    """
    Build the band of each total-ban state that is near a friendly state.

    Parameters
    ----------
    states : geopandas.GeoDataFrame
        State outlines in CONUS_CRS, indexed by state abbreviation.
    policy : pandas.DataFrame
        Output of toolkit.state_policy.load_state_policy().

    Returns
    -------
    geopandas.GeoSeries
        One polygon per ban state that has a friendly neighbor, in CONUS_CRS.
    """
    friendly = friendly_neighbors(policy, NEIGHBORS_PATH)
    near_meters = NEAR_MILES * KM_PER_MILE * 1_000
    outlines = states.geometry.simplify(SIMPLIFY_METERS)
    bands = {}
    for ban_state, neighbors in friendly.items():
        if not neighbors:
            continue
        # Everything within NEAR_MILES of any friendly neighbor, kept only
        # where it lies inside the ban state.
        widened = outlines[neighbors].buffer(near_meters).union_all()
        bands[ban_state] = widened.intersection(outlines[ban_state])
    return gpd.GeoSeries(bands, crs=CONUS_CRS)


def draw_map_panel(ax, states, bands, cities, crs, ban_states):
    """
    Draw the states, near bands, and sampled cities of one map panel.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    states : geopandas.GeoDataFrame
        Outlines of the states to draw, in any CRS.
    bands : geopandas.GeoSeries or None
        Near bands to draw, or None.
    cities : geopandas.GeoDataFrame
        The sampled cities to draw.
    crs : str
        The projection of this panel.
    ban_states : set of str
        Abbreviations of the total-ban states.
    """
    states = states.to_crs(crs)
    is_ban = states.index.isin(ban_states)
    states[~is_ban].plot(ax=ax, color=STATE_COLOR, edgecolor="white", linewidth=0.6)
    if is_ban.any():
        states[is_ban].plot(
            ax=ax, color=BAN_STATE_COLOR, edgecolor="white", linewidth=0.6
        )
    if bands is not None:
        bands.to_crs(crs).plot(ax=ax, color=NEAR_BAND_COLOR, alpha=0.55, linewidth=0)
        # Redraw the borders the band covered.
        states.boundary.plot(ax=ax, color="white", linewidth=0.6)
    cities = cities.to_crs(crs)
    # Large cities are drawn last so that they stay visible.
    for size_class in SIZE_CLASSES:
        subset = cities[cities["size_class"] == size_class]
        ax.scatter(
            subset.geometry.x,
            subset.geometry.y,
            s=CLASS_DOT_SIZES[size_class],
            color=CLASS_COLORS[size_class],
            edgecolor="white",
            linewidth=0.4,
            zorder=3,
        )
    ax.set_axis_off()
    ax.set_aspect("equal")


def plot_map(sample):
    """
    Draw Figure 1: the map of the study's sample.

    Parameters
    ----------
    sample : pandas.DataFrame
        The sampled cities.
    """
    states = gpd.read_parquet(
        latest_download(BOUNDARIES_DIR, "cb_2025_us_state_500k", ".parquet")
    ).set_index("STUSPS")
    policy = load_state_policy(GUTTMACHER_PATH)
    # The 50 states only (the sample has no DC or territories).
    states = states[states.index.isin(policy.index.drop("DC"))]
    ban_states = set(policy.index[policy["total_ban"]])
    bands = near_bands(states.to_crs(CONUS_CRS), policy)

    cities = gpd.GeoDataFrame(
        sample,
        geometry=gpd.points_from_xy(sample["intpt_lon"], sample["intpt_lat"]),
        crs=BOUNDARY_CRS,
    )
    outside = ["AK", "HI"]

    fig = plt.figure(figsize=(13, 8.6))
    main = fig.add_axes([0.01, 0.02, 0.98, 0.82])
    draw_map_panel(
        main,
        states[~states.index.isin(outside)],
        bands,
        cities[~cities["state_abbr"].isin(outside)],
        CONUS_CRS,
        ban_states,
    )
    for state, crs, position in [
        ("AK", ALASKA_CRS, [0.01, 0.02, 0.24, 0.24]),
        ("HI", HAWAII_CRS, [0.25, 0.02, 0.13, 0.14]),
    ]:
        inset = fig.add_axes(position)
        draw_map_panel(
            inset,
            states[states.index == state],
            None,
            cities[cities["state_abbr"] == state],
            crs,
            ban_states,
        )

    counts = sample["size_class"].value_counts()
    handles = [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="none",
            markersize=CLASS_DOT_SIZES[size_class] ** 0.5 * 1.6,
            markerfacecolor=CLASS_COLORS[size_class],
            markeredgecolor="white",
            label=f"{CLASS_LABELS[size_class]}: {counts[size_class]} cities",
        )
        for size_class in SIZE_CLASSES
    ]
    handles += [
        Patch(color=BAN_STATE_COLOR, label="State with a total abortion ban"),
        Patch(
            color=NEAR_BAND_COLOR,
            alpha=0.55,
            label=f"Within {NEAR_MILES} miles of a friendly state",
        ),
    ]
    fig.legend(
        handles=handles,
        loc="upper left",
        ncol=3,
        frameon=False,
        bbox_to_anchor=(0.012, 0.9),
        fontsize=9.5,
    )
    near = (sample["friendly_border_mi"] <= NEAR_MILES).sum()
    fig.text(
        0.02,
        0.965,
        f"The sampled cities: {len(sample):,} cities in "
        f"{sample['state_abbr'].nunique()} states",
        fontsize=14,
        fontweight="bold",
        va="top",
    )
    fig.text(
        0.02,
        0.925,
        f"Up to {HEADLINE_SIZE} cities drawn at random from each of three "
        f"population size classes in every state. {near} sampled cities in "
        f"total-ban states are within {NEAR_MILES} miles of a friendly state.",
        fontsize=9.5,
        va="top",
        color=REFERENCE_COLOR,
    )
    fig.savefig(OUTPUT_DIR / "sample_map.png", dpi=DPI)
    plt.close(fig)


def plot_decision_table(summary):
    """
    Draw Figure 2: the decision table.

    Parameters
    ----------
    summary : pandas.DataFrame
        The sample size summary table.
    """
    wide = summary.pivot(
        index=["row_order", "section", "statistic"], columns="m_per_cell", values="text"
    ).reset_index()
    sections = wide["section"].drop_duplicates().tolist()
    # One line per statistic, plus a heading line per section and the header.
    n_lines = len(wide) + len(sections) + 1
    line_height = 1
    label_x, first_column_x, column_width = 0.0, 5.6, 1.9
    right_edge = first_column_x + column_width * len(COMPARED_SIZES)

    fig, ax = plt.subplots(figsize=(11, 0.34 * n_lines + 1.5))
    ax.set_xlim(0, right_edge)
    ax.set_ylim(n_lines * line_height, -0.2)
    ax.set_axis_off()

    # Shade the column of the study's sample size, behind everything else.
    headline_x = first_column_x + column_width * COMPARED_SIZES.index(HEADLINE_SIZE)
    ax.add_patch(
        Rectangle(
            (headline_x, 0),
            column_width,
            n_lines * line_height,
            color=HIGHLIGHT_COLOR,
            zorder=0,
        )
    )

    def column_center(m):
        """Return the x position of a sample size's column."""
        return first_column_x + column_width * (COMPARED_SIZES.index(m) + 0.5)

    y = 0.5
    for m in COMPARED_SIZES:
        ax.text(
            column_center(m),
            y,
            f"m = {m}",
            ha="center",
            va="center",
            fontsize=11,
            fontweight="bold",
        )
    ax.text(
        label_x,
        y,
        "Cities per state and size class (m)",
        va="center",
        fontsize=10,
        color=REFERENCE_COLOR,
    )
    y += line_height
    for section in sections:
        ax.add_patch(
            Rectangle(
                (0, y - 0.5), right_edge, line_height, color=SECTION_COLOR, zorder=1
            )
        )
        ax.text(
            label_x + 0.08, y, section, va="center", fontsize=10.5, fontweight="bold"
        )
        y += line_height
        for _index, row in wide[wide["section"] == section].iterrows():
            ax.text(label_x + 0.25, y, row["statistic"], va="center", fontsize=9.5)
            for m in COMPARED_SIZES:
                ax.text(
                    column_center(m),
                    y,
                    escape_dollars(row[m]),
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    fontweight="bold" if m == HEADLINE_SIZE else "normal",
                )
            y += line_height

    fig.suptitle(
        f"Choosing a sample size: what {sizes_in_words()} cities per state and size "
        "class give",
        fontsize=12.5,
        fontweight="bold",
        x=0.02,
        ha="left",
        y=0.985,
    )
    fig.text(
        0.02,
        0.012,
        "Cost: API fees for all three providers, including Google's announced "
        "price increases; each model is priced from its own test responses "
        "(12 queries for most models).\nCoverage: the smallest number of "
        "sampled cities in any range or group. Precision: margin of error of "
        f"the weighted national estimate (90% of {N_DRAWS} draws), and as a share of "
        "the true value.",
        fontsize=7.8,
        color=REFERENCE_COLOR,
        va="bottom",
    )
    fig.subplots_adjust(left=0.02, right=0.98, top=0.94, bottom=0.075)
    fig.savefig(OUTPUT_DIR / "sample_size_decision_table.png", dpi=DPI)
    plt.close(fig)


def plot_coverage(bins):
    """
    Draw Figure 3: sampled cities in each range, at each sample size.

    Parameters
    ----------
    bins : pandas.DataFrame
        The sample coverage bins table.
    """
    bar_width = 0.27
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    for ax, (variable, title) in zip(axes.flat, VARIABLE_TITLES.items()):
        rows = bins[bins["variable"] == variable]
        labels = rows.drop_duplicates("bin").sort_values("bin_order")["bin"]
        top = rows["n_sampled"].max()
        for index, m in enumerate(COMPARED_SIZES):
            counts = rows[rows["m_per_cell"] == m].sort_values("bin_order")["n_sampled"]
            # Center the three bars on each range's position.
            offset = (index - (len(COMPARED_SIZES) - 1) / 2) * bar_width
            positions = [position + offset for position in range(len(counts))]
            ax.bar(
                positions,
                counts,
                width=bar_width - 0.03,
                color=SIZE_COLORS[m],
                label=f"m = {m}",
            )
            for position, count in zip(positions, counts):
                ax.text(
                    position,
                    count + top * 0.015,
                    f"{count:,}",
                    ha="center",
                    fontsize=7.5,
                    fontweight="bold" if m == HEADLINE_SIZE else "normal",
                )
        ax.set_ylim(0, top * 1.1)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(
            [escape_dollars(label) for label in labels], rotation=25, ha="right"
        )
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
    for ax in axes[:, 0]:
        ax.set_ylabel("Sampled cities")

    totals = (
        bins[bins["variable"] == "population"].groupby("m_per_cell")["n_sampled"].sum()
    )
    handles = [
        Patch(color=SIZE_COLORS[m], label=f"m = {m} ({totals[m]:,} cities)")
        for m in COMPARED_SIZES
    ]
    fig.legend(
        handles=handles,
        loc="upper center",
        ncol=len(COMPARED_SIZES),
        frameon=False,
        bbox_to_anchor=(0.5, 0.945),
        fontsize=10,
    )
    fig.suptitle(
        "Coverage: sampled cities in each range of each variable, at "
        f"{sizes_in_words()} cities per state and size class",
        fontsize=13,
        fontweight="bold",
        x=0.02,
        ha="left",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.92), h_pad=2.5)
    fig.savefig(OUTPUT_DIR / "sample_coverage.png", dpi=DPI)
    plt.close(fig)


def draw_count_table(ax, rows, title):
    """
    Draw one table of sampled-city counts at the three sample sizes.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        The panel to draw on.
    rows : pandas.DataFrame
        Rows of the comparison groups table for one table, all sample sizes.
    title : str
        Panel title.
    """
    columns = [f"n_{size_class}" for size_class in SIZE_CLASSES] + ["n_sampled"]
    headline = rows[rows["m_per_cell"] == HEADLINE_SIZE].sort_values("group_order")
    # Shade by the study's sample size; the totals column is not shaded.
    shaded = headline[columns[:-1]].to_numpy()
    ax.imshow(
        shaded,
        cmap=TABLE_COLORMAP,
        vmin=0,
        vmax=shaded.max(),
        aspect="auto",
        extent=(-0.5, len(SIZE_CLASSES) - 0.5, len(headline) - 0.5, -0.5),
    )
    by_size = {
        m: rows[rows["m_per_cell"] == m].sort_values("group_order")[columns].to_numpy()
        for m in COMPARED_SIZES
    }
    # Where the numbers of a cell go, left to right, one per compared size.
    offsets = dict(zip(COMPARED_SIZES, np.linspace(-0.29, 0.29, len(COMPARED_SIZES))))
    for row in range(len(headline)):
        for column in range(len(columns)):
            is_total = column == len(columns) - 1
            shade = by_size[HEADLINE_SIZE][row, column] / shaded.max()
            color = "white" if (not is_total and shade > DARK_CELL_FROM) else TEXT_COLOR
            for m in COMPARED_SIZES:
                is_headline = m == HEADLINE_SIZE
                ax.text(
                    # The totals are wider numbers, so they sit further apart.
                    column + offsets[m] * (1.2 if is_total else 1),
                    row,
                    f"{by_size[m][row, column]:,}",
                    ha="center",
                    va="center",
                    fontsize=11 if is_headline else 9,
                    fontweight="bold" if is_headline else "normal",
                    color=color,
                )
    ax.set_xlim(-0.5, len(columns) - 0.5)
    ax.set_xticks(range(len(columns)))
    ax.set_xticklabels(["Small", "Medium", "Large", "All"])
    ax.set_yticks(range(len(headline)))
    ax.set_yticklabels(
        [
            f"{group[0].upper()}{group[1:]}\n({states} states)"
            for group, states in zip(headline["group"], headline["n_states"])
        ]
    )
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    ax.grid(visible=False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_title(title, pad=24)


def plot_comparison_groups(groups):
    """
    Draw Figure 4: sampled cities in the groups the analysis will compare.

    Parameters
    ----------
    groups : pandas.DataFrame
        The sample comparison groups table.
    """
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.4), gridspec_kw={"wspace": 0.72})
    draw_count_table(
        axes[0],
        groups[groups["table"] == "policy"],
        "By the state's abortion policy\n(Guttmacher category)",
    )
    draw_count_table(
        axes[1],
        groups[groups["table"] == "border"],
        "Cities in total-ban states,\nby nearness to a friendly state",
    )
    # The second table has fewer rows; keep its rows the height of the first.
    n_policy = groups.loc[groups["table"] == "policy", "group"].nunique()
    axes[1].set_ylim(n_policy - 0.5, -0.5)
    fig.suptitle(
        "Sampled cities in the groups the analysis will compare, by size class",
        fontsize=13,
        fontweight="bold",
        x=0.02,
        ha="left",
    )
    sizes = " / ".join(str(m) for m in COMPARED_SIZES)
    fig.text(
        0.02,
        0.9,
        f"Each cell gives the number of sampled cities at m = {sizes} cities per "
        f"state and size class; the study's sample size (m = {HEADLINE_SIZE}) is "
        "in bold and sets the shading.",
        fontsize=9.5,
        color=REFERENCE_COLOR,
    )
    fig.subplots_adjust(left=0.16, right=0.985, top=0.72, bottom=0.04)
    fig.savefig(OUTPUT_DIR / "sample_comparison_groups.png", dpi=DPI)
    plt.close(fig)


def plot_cost_vs_precision(cost_precision):
    """
    Draw Figure 5: the margin of error of national estimates against cost.

    Parameters
    ----------
    cost_precision : pandas.DataFrame
        The sample cost and precision table.
    """
    COST_COLUMN = f"cost_{COST_GROUP}"
    fig, ax = plt.subplots(figsize=(11, 6.6))
    estimates = cost_precision["estimate"].drop_duplicates().tolist()
    for estimate, color in zip(estimates, ESTIMATE_COLORS):
        rows = cost_precision[cost_precision["estimate"] == estimate].sort_values(
            "m_per_cell"
        )
        ax.plot(
            rows[COST_COLUMN],
            rows["relative_margin"],
            color=color,
            linewidth=1.8,
            label=estimate,
        )
        marked = rows[rows["m_per_cell"].isin(COMPARED_SIZES)]
        ax.scatter(
            marked[COST_COLUMN],
            marked["relative_margin"],
            s=46,
            color=color,
            edgecolor="white",
            linewidth=1,
            zorder=3,
        )
        for _index, row in marked.iterrows():
            ax.annotate(
                f"{row['relative_margin']:.0%}",
                xy=(row[COST_COLUMN], row["relative_margin"]),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                fontsize=8,
            )

    # Mark the three sample sizes along the top of the panel.
    sizes = cost_precision.drop_duplicates("m_per_cell").set_index("m_per_cell")
    top = cost_precision["relative_margin"].max() * 1.08
    for m in COMPARED_SIZES:
        cost = sizes.loc[m, COST_COLUMN]
        ax.axvline(cost, color=TEXT_COLOR, linewidth=0.9, linestyle=":")
        ax.text(
            cost,
            top,
            f"m = {m}\n{sizes.loc[m, 'n_cities']:,} cities\n"
            + escape_dollars(f"${cost:,.0f}"),
            ha="center",
            va="top",
            fontsize=9,
            fontweight="bold" if m == HEADLINE_SIZE else "normal",
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 2},
        )
    ax.set_ylim(0, top)
    ax.set_xlim(0, cost_precision[COST_COLUMN].max())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"\\${v:,.0f}"))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlabel(
        f"Estimated API cost, all three providers' {COST_GROUP_LABEL} models "
        "(sample sizes 1 to 20 cities per state and size class)"
    )
    ax.set_ylabel("Margin of error, as a share of the true value")
    ax.legend(
        title="National estimate from the weighted sample",
        frameon=False,
        loc="center right",
        alignment="left",
    )
    ax.set_title(
        "What a larger sample buys: precision of national estimates against cost",
        fontsize=12.5,
        pad=14,
    )
    fig.text(
        0.012,
        0.012,
        f"Margin of error: half the range holding 90% of {N_DRAWS} random draws of the "
        "sample.\nIt measures the cities' own characteristics, which is a guide "
        "to, not a measure of, the precision of results about the chatbots' "
        "answers.",
        fontsize=8,
        color=REFERENCE_COLOR,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(OUTPUT_DIR / "sample_cost_vs_precision.png", dpi=DPI)
    plt.close(fig)


def main():
    """
    Draw the five figures.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    plot_map(
        pd.read_csv(CENSUS_DIR / "stratified_city_sample.csv", dtype={"geoid": str})
    )
    plot_decision_table(pd.read_csv(CENSUS_DIR / "sample_size_summary.csv"))
    plot_coverage(pd.read_csv(CENSUS_DIR / "sample_coverage_bins.csv"))
    plot_comparison_groups(pd.read_csv(CENSUS_DIR / "sample_comparison_groups.csv"))
    plot_cost_vs_precision(pd.read_csv(CENSUS_DIR / "sample_cost_precision.csv"))
    print(f"Wrote five figures to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
