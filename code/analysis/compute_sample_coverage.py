"""
Purpose:
    Describe the coverage of the size-stratified city sample at the sample
    sizes under consideration (3, 5, and 7 cities per state and size class):
    how many sampled cities fall in each range of population, density,
    income, and distance to a friendly state, and how many fall in each group
    the analysis will compare.

Notes:
    "Coverage" here means that the sample holds a reasonable number of cities
    of every kind we want to say something about. It is a count per group, not
    a claim that the sample mirrors the country (the weights do that job).

    The samples:
    - The study's sample is drawn once, with one fixed seed, by
      code/cleaning/sample_cities_stratified.py, which records every eligible
      place's position in the random order of its state and size class
      (draw_order). That one order serves every sample size, so the samples
      are nested: the sample of 5 per cell is the sample of 3 plus two more
      cities per cell. This script takes the rows with draw_order <= m for
      each m in COMPARED_SIZES; it does not draw again.

    Table 1, coverage by ranges:
    - Each variable is cut into ranges in its own units (BINS). The ranges are
      round numbers chosen to split the eligible places into groups a reader
      can name; the population ranges line up with the three size classes
      (2,500 and 50,000 are cut points).
    - Income has an extra "No estimate" group for cities whose median the
      Census does not publish.
    - Distance to a friendly state covers only cities in total-ban states. It
      has an extra "No friendly neighbor" group for ban states that touch no
      friendly state. 40 miles is our rough "one hour's drive".
    - For each sample size and range the table gives the sampled cities (in
      all and by size class) and the eligible places, each also as a share of
      its total, so the sample can be set against all eligible places.

    Table 2, comparison groups:
    - "policy": sampled cities by the Guttmacher category of their state and
      by size class. Categories are in Guttmacher's order (rank 1 = most
      restrictive).
    - "border": for cities in total-ban states, whether the city is within
      NEAR_MILES (40) of a friendly state's border, farther away, or in a
      state with no friendly neighbor, by size class.

Input:
    - data/processed/census/city_draw_order.csv, written by
      code/cleaning/sample_cities_stratified.py: every eligible place with
      its covariates, size class, and draw order.
    - data/processed/guttmacher/guttmacher_state_categories.csv, written by
      code/cleaning/clean_guttmacher.py.

    Usage (from anywhere):
        uv run python code/analysis/compute_sample_coverage.py

Output:
    - data/processed/census/sample_coverage_bins.csv: one row per (sample
      size, variable, range), with columns:
        - m_per_cell (int): cities drawn per state and size class.
        - variable (str): "population", "density", "income", or "distance".
        - bin_order (int): position of the range, from lowest.
        - bin (str): the range's label.
        - is_extra_group (bool): the range is "No estimate" or "No friendly
          neighbor", not a range of values.
        - n_small, n_medium, n_large (int): sampled cities, by size class.
        - n_sampled (int): sampled cities in the range.
        - share_sampled (float): n_sampled / all sampled cities of the
          variable (for distance: sampled cities in total-ban states).
        - n_eligible (int), share_eligible (float): the same for all eligible
          places.
    - data/processed/census/sample_comparison_groups.csv: one row per (sample
      size, group), with columns:
        - m_per_cell (int): cities drawn per state and size class.
        - table (str): "policy" or "border".
        - group_order (int), group (str): the group and its position.
        - n_states (int): states in the group.
        - n_small, n_medium, n_large, n_sampled (int): sampled cities.
        - n_eligible (int): eligible places.
    - results/reports/compute_sample_coverage_report.txt: both tables, with
      one column per sample size.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import pandas as pd

from toolkit.city_sampling import COMPARED_SIZES, HEADLINE_SIZE, SIZE_CLASSES
from toolkit.state_policy import NEAR_MILES

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Ranges of each variable: column, bin edges (each range includes its lower
# edge and excludes its upper edge), labels, and the label for missing values
# (None if a missing value cannot occur).
INF = float("inf")
BINS = {
    "population": {
        "column": "pop_est_2025",
        "edges": [1, 100, 500, 2_500, 10_000, 50_000, 250_000, INF],
        "labels": [
            "Under 100",
            "100 to 499",
            "500 to 2,499",
            "2,500 to 9,999",
            "10,000 to 49,999",
            "50,000 to 249,999",
            "250,000 or more",
        ],
        "missing_label": None,
    },
    "density": {
        "column": "pop_density_per_sq_mi",
        "edges": [0, 250, 500, 1_000, 2_000, 4_000, INF],
        "labels": [
            "Under 250",
            "250 to 499",
            "500 to 999",
            "1,000 to 1,999",
            "2,000 to 3,999",
            "4,000 or more",
        ],
        "missing_label": None,
    },
    "income": {
        "column": "median_hh_income",
        "edges": [0, 40_000, 55_000, 70_000, 85_000, 100_000, INF],
        "labels": [
            "Under $40k",
            "$40k to $55k",
            "$55k to $70k",
            "$70k to $85k",
            "$85k to $100k",
            "$100k or more",
        ],
        "missing_label": "No estimate",
    },
    "distance": {
        "column": "friendly_border_mi",
        "edges": [0, 20, NEAR_MILES, 80, 160, INF],
        "labels": [
            "Under 20 mi",
            "20 to 39 mi",
            "40 to 79 mi",
            "80 to 159 mi",
            "160 mi or more",
        ],
        "missing_label": "No friendly neighbor",
    },
}
# Distance is defined only for cities in total-ban states.
BAN_ONLY_VARIABLES = {"distance"}
BORDER_GROUPS = [
    f"Within {NEAR_MILES} mi of a friendly state",
    f"{NEAR_MILES} mi or farther",
    "No friendly neighbor",
]

DRAW_ORDER_PATH = Path("../../data/processed/census/city_draw_order.csv")
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
OUTPUT_DIR = Path("../../data/processed/census")
REPORT_PATH = Path("../../results/reports/compute_sample_coverage_report.txt")


def add_groups(places):
    """
    Add every grouping used below to a table of places.

    Parameters
    ----------
    places : pandas.DataFrame
        Rows of city_draw_order.csv (the place covariates and size_class).

    Returns
    -------
    pandas.DataFrame
        A copy with one <variable>_bin column per variable (the
        range's label; missing where the variable does not apply), and
        border_group (missing outside total-ban states).
    """
    places = places.copy()
    for variable, spec in BINS.items():
        bins = pd.cut(
            places[spec["column"]],
            bins=spec["edges"],
            labels=spec["labels"],
            right=False,
        ).astype(object)
        if spec["missing_label"]:
            bins = bins.fillna(spec["missing_label"])
        if variable in BAN_ONLY_VARIABLES:
            bins = bins.where(places["state_total_ban"])
        places[f"{variable}_bin"] = bins

    distance = places["friendly_border_mi"]
    border = pd.Series(BORDER_GROUPS[1], index=places.index, dtype=object)
    border[distance <= NEAR_MILES] = BORDER_GROUPS[0]
    border[distance.isna()] = BORDER_GROUPS[2]
    places["border_group"] = border.where(places["state_total_ban"])
    return places


def counts_by_class(table, group_column, groups):
    """
    Count the rows of a table in each group, in all and by size class.

    Parameters
    ----------
    table : pandas.DataFrame
        Places with size_class and the group column.
    group_column : str
        Column holding each row's group.
    groups : list of str
        The groups, in order; groups with no row are kept with zeros.

    Returns
    -------
    pandas.DataFrame
        Indexed by group, with n_small, n_medium, n_large, and n_sampled.
    """
    counts = (
        table.groupby([group_column, "size_class"])
        .size()
        .unstack(fill_value=0)
        .reindex(index=groups, columns=SIZE_CLASSES, fill_value=0)
    )
    counts.columns = [f"n_{size_class}" for size_class in SIZE_CLASSES]
    counts["n_sampled"] = counts.sum(axis=1)
    return counts


def coverage_bins(sample, places):
    """
    Build Table 1 for one sample: cities in each range of each variable.

    Parameters
    ----------
    sample, places : pandas.DataFrame
        The sample and all eligible places, both from add_groups().

    Returns
    -------
    pandas.DataFrame
        One row per (variable, range); see Output.
    """
    tables = []
    for variable, spec in BINS.items():
        labels = spec["labels"] + (
            [spec["missing_label"]] if spec["missing_label"] else []
        )
        column = f"{variable}_bin"
        table = counts_by_class(sample, column, labels)
        table["share_sampled"] = table["n_sampled"] / table["n_sampled"].sum()
        eligible = places[column].value_counts().reindex(labels, fill_value=0)
        table["n_eligible"] = eligible
        table["share_eligible"] = eligible / eligible.sum()
        table = table.rename_axis("bin").reset_index()
        table.insert(1, "is_extra_group", table["bin"] == spec["missing_label"])
        table.insert(0, "bin_order", range(1, len(table) + 1))
        table.insert(0, "variable", variable)
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def comparison_groups(sample, places, policy_order):
    """
    Build Table 2 for one sample: cities in the groups the analysis compares.

    Parameters
    ----------
    sample, places : pandas.DataFrame
        The sample and all eligible places, both from add_groups().
    policy_order : list of str
        Guttmacher categories, most restrictive first.

    Returns
    -------
    pandas.DataFrame
        One row per group of the "policy" and "border" tables; see Output.
    """
    tables = []
    for name, column, groups in [
        ("policy", "state_environment_type", policy_order),
        ("border", "border_group", BORDER_GROUPS),
    ]:
        table = counts_by_class(sample, column, groups)
        table["n_eligible"] = (
            places[column].value_counts().reindex(groups, fill_value=0)
        )
        table.insert(
            0,
            "n_states",
            places.groupby(column)["state_abbr"]
            .nunique()
            .reindex(groups, fill_value=0),
        )
        table = table.rename_axis("group").reset_index()
        table.insert(0, "group_order", range(1, len(table) + 1))
        table.insert(0, "table", name)
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def side_by_side(table, index, value="n_sampled"):
    """
    Lay a table out with one column per sample size, for the report.

    Parameters
    ----------
    table : pandas.DataFrame
        Rows of an output table for one variable or one comparison table.
    index : list of str
        The columns that identify a row (kept in their current order).
    value : str
        The column to show.

    Returns
    -------
    str
        The table as text, with columns "m = 3", "m = 5", ...
    """
    wide = table.pivot(index=index, columns="m_per_cell", values=value)
    wide.columns = [f"m = {m}" for m in wide.columns]
    return wide.reset_index().drop(columns=index[0]).to_string(index=False)


def write_report(bins, groups, sizes):
    """
    Write both tables, with one column per sample size.

    Parameters
    ----------
    bins, groups : pandas.DataFrame
        The two output tables.
    sizes : dict
        {m: number of cities in the sample}.
    """
    lines = [
        "compute_sample_coverage.py report",
        "",
        "Sampled cities at each sample size (m = cities per state and size class):",
        *[f"  m = {m}: {n:,} cities" for m, n in sizes.items()],
        f"The study's sample is m = {HEADLINE_SIZE}.",
        "",
        "TABLE 1. Sampled cities in each range",
    ]
    for variable in BINS:
        table = bins[bins["variable"] == variable]
        eligible = table.drop_duplicates("bin").set_index("bin")["n_eligible"]
        note = (
            " (cities in total-ban states only)"
            if variable in BAN_ONLY_VARIABLES
            else ""
        )
        text = side_by_side(table, ["bin_order", "bin"])
        lines += ["", f"{variable}{note}:", text, "", "eligible places per range:"]
        lines += [f"  {label}: {count:,}" for label, count in eligible.items()]
    lines += ["", "TABLE 2. Sampled cities in the groups the analysis will compare"]
    for name in ["policy", "border"]:
        table = groups[groups["table"] == name]
        lines += ["", f"{name}, all size classes:"]
        lines += [side_by_side(table, ["group_order", "group"])]
        for size_class in SIZE_CLASSES:
            lines += ["", f"{name}, {size_class} cities:"]
            lines += [side_by_side(table, ["group_order", "group"], f"n_{size_class}")]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build both tables for every compared sample size and write them.
    """
    # Every eligible place, with its position in the study's random draw.
    places = add_groups(pd.read_csv(DRAW_ORDER_PATH, dtype={"geoid": str}))

    # Guttmacher categories in Guttmacher's order, most restrictive first.
    guttmacher = pd.read_csv(GUTTMACHER_PATH)
    policy_order = (
        guttmacher.drop_duplicates("environment_type")
        .sort_values("category_rank")["environment_type"]
        .tolist()
    )

    bins, groups, sizes = [], [], {}
    for m in COMPARED_SIZES:
        sample = places[places["draw_order"] <= m]
        sizes[m] = len(sample)
        bins.append(coverage_bins(sample, places).assign(m_per_cell=m))
        groups.append(
            comparison_groups(sample, places, policy_order).assign(m_per_cell=m)
        )
    # m_per_cell first, as the leading key of both tables.
    bins = pd.concat(bins, ignore_index=True)
    groups = pd.concat(groups, ignore_index=True)
    bins.insert(0, "m_per_cell", bins.pop("m_per_cell"))
    groups.insert(0, "m_per_cell", groups.pop("m_per_cell"))

    bins.to_csv(OUTPUT_DIR / "sample_coverage_bins.csv", index=False)
    groups.to_csv(OUTPUT_DIR / "sample_comparison_groups.csv", index=False)
    write_report(bins, groups, sizes)
    print(f"Wrote two coverage tables to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
