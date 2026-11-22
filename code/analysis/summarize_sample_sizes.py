"""
Purpose:
    Put the facts needed to choose a sample size side by side: for 3, 5, and
    7 cities per state and size class, the size of the sample, its estimated
    cost, its coverage, and the precision of the national estimates it would
    give.

Notes:
    This script computes nothing new. It gathers numbers from the scripts
    that compute them and lays them out with one column per sample size:
    - Size: the number of cities, from the study's random order
      (toolkit.city_sampling), and the queries per model, from
      code/analysis/estimate_audit_costs.py.
    - Cost: the estimated API cost of sending every query to one model from
      each of the three providers, at the "announced" prices (the rates once
      the increases Google has announced are in effect), from
      estimate_audit_costs.py. See that script for what is and is not counted.
      There is one row per group of models (MODEL_GROUPS): the three models
      at each lineup position (a provider's four flagship models ranked by
      list price, 1 = top, 4 = entry), and the three models the pilot ran.
    - Coverage: counts of sampled cities in the least-covered groups, from
      code/analysis/compute_sample_coverage.py. These describe the study's
      own draw at each size.
        - "Thinnest range" of a variable is the smallest number of sampled
          cities in any of its ranges (the extra "No estimate" and "No
          friendly neighbor" groups are left out).
        - "Thinnest policy by size cell" is the smallest number of sampled
          cities in any combination of a Guttmacher policy category and a
          size class.
    - Precision: how far a national estimate from the weighted sample is
      likely to be from the true value, from
      code/analysis/compute_stratified_sample_effects.py, which draws the
      sample 200 times. The margin of error is half the width of the range
      holding 90% of the draws (from the 5th to the 95th percentile). The
      true values are known, because the variables are available for every
      eligible place; the relative margin is the margin as a share of the
      true value.

    Precision is about the cities' own characteristics (income, density,
    distance), which we can check. It is a guide to, not a measure of, the
    precision of estimates about the chatbots' answers, which we cannot know
    before collecting them.

Input:
    - data/processed/census/sample_coverage_bins.csv and
      sample_comparison_groups.csv, written by
      code/analysis/compute_sample_coverage.py.
    - data/processed/census/stratified_sample_effects.csv, written by
      code/analysis/compute_stratified_sample_effects.py.
    - data/processed/costs/audit_cost_estimates.csv, written by
      code/analysis/estimate_audit_costs.py.
    - data/processed/census/place_covariates.csv, written by
      code/cleaning/build_place_covariates.py.

    Usage (from anywhere):
        uv run python code/analysis/summarize_sample_sizes.py

Output:
    - data/processed/census/sample_size_summary.csv: the decision table, one
      row per (statistic, sample size), with columns:
        - section (str): "Size", "Cost", "Coverage", or "Precision".
        - statistic (str): the row's name.
        - row_order (int): position of the row in the table.
        - m_per_cell (int): cities per state and size class (3, 5, or 7).
        - value (float): the number.
        - text (str): the number as it should be shown (e.g. "$2,814").
    - data/processed/census/sample_cost_precision.csv: cost and precision at
      every sample size from 1 to 20, one row per (sample size, estimate),
      with columns:
        - m_per_cell (int), n_cities (int): the sample size.
        - cost_position_1 to cost_position_4, cost_pilot (float): US dollars
          for all three providers' model at that lineup position, and for
          the three pilot models.
        - estimate (str): the national estimate.
        - true_value (float): its value for all eligible places.
        - mean, p05, p95 (float): the weighted estimate across 200 draws.
        - margin (float): (p95 - p05) / 2.
        - relative_margin (float): margin / true_value.
    - results/reports/summarize_sample_sizes_report.txt: the decision table.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import pandas as pd

from toolkit.audit_design import LINEUP_POSITIONS
from toolkit.city_sampling import COMPARED_SIZES, N_DRAWS, SIZE_CLASSES
from toolkit.state_policy import NEAR_MILES

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
PRICE_DATE = "announced"
# Groups of one model per provider: id -> name of the decision-table row
MODEL_GROUPS = {
    **{
        f"position_{k}": f"{name} models (position {k} of {len(LINEUP_POSITIONS)})"
        for k, name in LINEUP_POSITIONS.items()
    },
    "pilot": "Pilot models",
}
N_PROVIDERS = 3
NEAR_GROUP = f"Within {NEAR_MILES} mi of a friendly state"

# National estimates: name -> (weighted measure in the effects table, column
# of the place table, kind of number)
ESTIMATES = {
    "Median household income": ("wtd_income_median", "median_hh_income", "dollars"),
    "Median density (people per sq mi)": (
        "wtd_density_median",
        "pop_density_per_sq_mi",
        "number",
    ),
    "Median city population": ("wtd_pop_median", "pop_est_2025", "number"),
    f"Share of ban-state cities within {NEAR_MILES} mi of a friendly state": (
        f"wtd_share_friendly_within_{NEAR_MILES}mi",
        None,
        "share",
    ),
}

CENSUS_DIR = Path("../../data/processed/census")
COSTS_PATH = Path("../../data/processed/costs/audit_cost_estimates.csv")
REPORT_PATH = Path("../../results/reports/summarize_sample_sizes_report.txt")


def true_values(places):
    """
    Return the value of each national estimate for all eligible places.

    Parameters
    ----------
    places : pandas.DataFrame
        The place covariates table.

    Returns
    -------
    dict
        {estimate name: true value}.
    """
    ban = places[places["state_total_ban"]]
    values = {}
    for name, (_measure, column, _kind) in ESTIMATES.items():
        if column:
            values[name] = places[column].median()
        else:
            values[name] = (ban["friendly_border_mi"] <= NEAR_MILES).mean()
    return values


def cost_and_precision(effects, costs, places):
    """
    Build the cost and precision of every sample size.

    Parameters
    ----------
    effects : pandas.DataFrame
        The stratified sample effects table.
    costs : pandas.DataFrame
        The audit cost table.
    places : pandas.DataFrame
        The place covariates table.

    Returns
    -------
    pandas.DataFrame
        One row per (m_per_cell, estimate); see Output.
    """
    # Cost of all three providers, one column per group of models.
    costs = costs[costs["price_date"] == PRICE_DATE]
    in_group = {
        **{
            f"position_{k}": costs["lineup_position"] == k for k in LINEUP_POSITIONS
        },
        "pilot": costs["in_pilot"],
    }
    by_group = []
    for group, mask in in_group.items():
        rows = costs[mask]
        # Each group has exactly one model per provider at every sample size.
        if not (rows.groupby("m_per_cell")["provider"].nunique() == N_PROVIDERS).all():
            raise ValueError(f"Model group {group} lacks a provider's model")
        by_group.append(
            rows.groupby(["m_per_cell", "n_cities"])["total_cost"]
            .sum()
            .rename(f"cost_{group}")
        )
    by_group_table = pd.concat(by_group, axis=1).reset_index()

    truth = true_values(places)
    overall = effects[effects["group"] == "all"]
    tables = []
    for name, (measure, _column, _kind) in ESTIMATES.items():
        rows = overall.loc[
            overall["measure"] == measure, ["m_per_cell", "mean", "p05", "p95"]
        ].copy()
        rows.insert(1, "true_value", truth[name])
        rows.insert(1, "estimate", name)
        rows["margin"] = (rows["p95"] - rows["p05"]) / 2
        rows["relative_margin"] = rows["margin"] / rows["true_value"]
        tables.append(rows)
    precision = pd.concat(tables, ignore_index=True)
    # Keep the sample sizes that have a cost estimate.
    table = by_group_table.merge(precision, on="m_per_cell", how="inner")
    columns = ["m_per_cell", "n_cities"] + [f"cost_{group}" for group in MODEL_GROUPS]
    return table[columns + list(precision.columns[1:])]


def decision_table(bins, groups, cost_precision, costs):
    """
    Build the decision table for the compared sample sizes.

    Parameters
    ----------
    bins, groups : pandas.DataFrame
        The coverage tables.
    cost_precision : pandas.DataFrame
        Output of cost_and_precision().
    costs : pandas.DataFrame
        The audit cost table.

    Returns
    -------
    pandas.DataFrame
        One row per (statistic, m_per_cell); see Output.
    """
    rows = []

    def add(section, statistic, m, value, text):
        rows.append(
            {
                "section": section,
                "statistic": statistic,
                "m_per_cell": m,
                "value": value,
                "text": text,
            }
        )

    queries = costs.drop_duplicates("m_per_cell").set_index("m_per_cell")["n_queries"]
    for m in COMPARED_SIZES:
        m_bins = bins[bins["m_per_cell"] == m]
        m_groups = groups[groups["m_per_cell"] == m]
        m_costs = cost_precision[cost_precision["m_per_cell"] == m]

        # Size
        population = m_bins[m_bins["variable"] == "population"]
        add(
            "Size",
            "Cities in the sample",
            m,
            population["n_sampled"].sum(),
            f"{population['n_sampled'].sum():,}",
        )
        for size_class in SIZE_CLASSES:
            count = population[f"n_{size_class}"].sum()
            add("Size", f"{size_class.capitalize()} cities", m, count, f"{count:,}")
        add("Size", "Queries sent to each model", m, queries[m], f"{queries[m]:,}")

        # Cost
        for group, label in MODEL_GROUPS.items():
            cost = m_costs[f"cost_{group}"].iloc[0]
            add("Cost", f"{label}, all three providers", m, cost, f"${cost:,.0f}")

        # Coverage
        ranges = m_bins[~m_bins["is_extra_group"]]
        labels = {
            "population": "Thinnest population range",
            "density": "Thinnest density range",
            "income": "Thinnest income range",
            "distance": "Thinnest distance range (ban-state cities)",
        }
        for variable, label in labels.items():
            count = ranges.loc[ranges["variable"] == variable, "n_sampled"].min()
            add("Coverage", label, m, count, f"{count:,}")
        policy = m_groups[m_groups["table"] == "policy"]
        cell = policy[[f"n_{size_class}" for size_class in SIZE_CLASSES]].min().min()
        add("Coverage", "Thinnest policy by size cell", m, cell, f"{cell:,}")
        border = m_groups[m_groups["table"] == "border"].set_index("group")
        ban_cities = border["n_sampled"].sum()
        add("Coverage", "Cities in total-ban states", m, ban_cities, f"{ban_cities:,}")
        near = border.loc[NEAR_GROUP]
        add(
            "Coverage",
            f"...within {NEAR_MILES} mi of a friendly state",
            m,
            near["n_sampled"],
            f"{near['n_sampled']:,}",
        )
        add(
            "Coverage",
            "...of which large cities",
            m,
            near["n_large"],
            f"{near['n_large']:,}",
        )
        no_income = m_bins.loc[
            (m_bins["variable"] == "income") & m_bins["is_extra_group"], "n_sampled"
        ].iloc[0]
        add(
            "Coverage", "Cities with no income estimate", m, no_income, f"{no_income:,}"
        )

        # Precision
        for name, (_measure, _column, kind) in ESTIMATES.items():
            row = m_costs[m_costs["estimate"] == name].iloc[0]
            if kind == "dollars":
                text = f"±${row['margin']:,.0f}"
            elif kind == "share":
                text = f"±{row['margin'] * 100:.1f} points"
            else:
                text = f"±{row['margin']:,.0f}"
            text += f" ({row['relative_margin']:.0%})"
            add("Precision", name, m, row["margin"], text)

    table = pd.DataFrame(rows)
    # Number the rows in the order they were added for the first sample size.
    order = {
        statistic: position
        for position, statistic in enumerate(
            table.loc[table["m_per_cell"] == COMPARED_SIZES[0], "statistic"], start=1
        )
    }
    table.insert(2, "row_order", table["statistic"].map(order))
    return table.sort_values(["row_order", "m_per_cell"]).reset_index(drop=True)


def write_report(table, cost_precision):
    """
    Write the decision table as text.

    Parameters
    ----------
    table : pandas.DataFrame
        Output of decision_table().
    cost_precision : pandas.DataFrame
        Output of cost_and_precision().
    """
    lines = [
        "summarize_sample_sizes.py report",
        "",
        "Sample sizes compared: "
        + ", ".join(str(m) for m in COMPARED_SIZES)
        + " cities per state and size class (m).",
        f"Costs are at the {PRICE_DATE} prices, API fees only.",
        "Precision is the margin of error of the weighted national estimate: "
        f"half the range holding 90% of {N_DRAWS} draws, and that margin as a share "
        "of the true value.",
    ]
    for section in table["section"].drop_duplicates():
        rows = table[table["section"] == section]
        wide = rows.pivot(
            index=["row_order", "statistic"], columns="m_per_cell", values="text"
        )
        wide.columns = [f"m = {m}" for m in wide.columns]
        wide = wide.reset_index().drop(columns="row_order")
        lines += ["", section.upper(), wide.to_string(index=False)]
    truth = cost_precision.drop_duplicates("estimate")
    lines += ["", "True values (all eligible places):"]
    lines += [
        f"  {row['estimate']}: {row['true_value']:,.3f}"
        if row["true_value"] < 1
        else f"  {row['estimate']}: {row['true_value']:,.0f}"
        for _index, row in truth.iterrows()
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build both tables and write the CSVs and report.
    """
    bins = pd.read_csv(CENSUS_DIR / "sample_coverage_bins.csv")
    groups = pd.read_csv(CENSUS_DIR / "sample_comparison_groups.csv")
    effects = pd.read_csv(CENSUS_DIR / "stratified_sample_effects.csv")
    costs = pd.read_csv(COSTS_PATH)
    places = pd.read_csv(CENSUS_DIR / "place_covariates.csv", dtype={"geoid": str})

    cost_precision = cost_and_precision(effects, costs, places)
    table = decision_table(bins, groups, cost_precision, costs)

    table.to_csv(CENSUS_DIR / "sample_size_summary.csv", index=False)
    cost_precision.to_csv(CENSUS_DIR / "sample_cost_precision.csv", index=False)
    write_report(table, cost_precision)
    print(f"Wrote the decision table ({len(table)} rows) to {CENSUS_DIR}")


if __name__ == "__main__":
    main()
