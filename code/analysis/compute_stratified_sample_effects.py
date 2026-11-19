"""
Purpose:
    Describe the size-stratified random sample of cities at different sample
    sizes: for each number of cities drawn per state and size class (m),
    summarize the population, population density, and median household income
    of the sampled cities, and count the cities in total-ban states that are
    within about one hour's drive of a friendly neighboring state.

Notes:
    The sampling design:
    - Every eligible place is put in one of three population size classes,
      the same in every state (toolkit.city_sampling): small (fewer than 2,500
      people), medium (2,500 to 49,999), and large (50,000 or more).
    - A cell is one size class in one state. The sample takes m places at
      random from every cell; a cell with fewer than m places contributes all
      of them and is "exhausted". Some cells are empty (e.g. Vermont has no
      large place).

    Repeated draws:
    - The sample is random, so its summaries differ from one draw to the next.
      To show what to expect and how much it can vary, the sample is drawn
      N_DRAWS (200) times, with seeds 0 to N_DRAWS - 1. Each summary is then
      reported as its mean across the draws and the 5th and 95th percentiles
      across the draws (a 90% range).
    - Within one draw, the samples are nested: one random order of the places
      in each cell serves every m (the sample for m is the first m places of
      each cell), as in toolkit.city_sampling.add_draw_order().

    Values of m:
    - Every m from 1 to 20, then a coarser grid (M_GRID_COARSE) up to the
      number of places in the largest cell. At that last value every draw is
      the full set of eligible places, so the range across draws is zero.

    Groups:
    - Each sample is summarized four times: the "small", "medium", and "large"
      size classes, and "all" classes together.

    Measures (one value per draw, m, and group):
    - n_cities: cities in the sample. It does not vary across draws.
    - n_cells_exhausted: cells with m or fewer places, counting empty cells.
    - pop_median, density_median, income_median: medians over the sampled
      cities, unweighted. income_median uses the cities that have a value.
    - income_share_missing: share of sampled cities with no income value.
    - n_ban_cities: sampled cities in total-ban states.
    - n_friendly_within_<30|40|50>mi: of those, cities within that many
      straight-line miles of a friendly state's border. 40 miles is our rough
      "one hour's drive": about 55 road miles, with roads about 1.4
      times longer than the straight line between two points.
    - share_friendly_within_40mi: n_friendly_within_40mi / n_ban_cities.

    Weighted estimates (group "all" only):
    - Because every place has a known chance of being drawn, the sample can be
      weighted to estimate values for ALL eligible places. Each sampled place
      gets the weight N / n of its cell (toolkit.city_sampling). The measures
      wtd_pop_median, wtd_density_median, wtd_income_median, and
      wtd_share_friendly_within_40mi are these estimates. Comparing them with
      the true values for all eligible places (which we know, because the
      covariates are available for every place) shows how well the sample
      represents all places.

Input:
    - data/processed/census/place_covariates.csv, written by
      code/cleaning/build_place_covariates.py.

    Usage (from anywhere; takes about a minute):
        uv run python code/analysis/compute_stratified_sample_effects.py

Output:
    - data/processed/census/stratified_sample_draws.csv: one row per (draw, m,
      group), with columns:
        - draw (int): the draw's seed, 0 to N_DRAWS - 1.
        - m_per_cell (int): cities drawn per state and size class.
        - group (str): "small", "medium", "large", or "all".
        - one column per measure listed above (the wtd_ columns are empty for
          the size-class groups).
    - data/processed/census/stratified_sample_effects.csv: the draws
      summarized, one row per (m_per_cell, group, measure), with columns:
        - m_per_cell (int), group (str): as above.
        - measure (str): the measure's name.
        - mean (float): mean across draws.
        - p05, p95 (float): 5th and 95th percentiles across draws.
    - results/reports/compute_stratified_sample_effects_report.txt: cell
      sizes and the summaries at a few values of m.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import pandas as pd

from toolkit.city_sampling import (
    COMPARED_SIZES,
    N_DRAWS,
    SIZE_CLASSES,
    STRATIFIED_CELLS,
    add_draw_order,
    assign_size_class,
    cell_sizes,
    weighted_median,
)
from toolkit.state_policy import NEAR_MILES

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
M_GRID_FINE = list(range(1, 21))
M_GRID_COARSE = [25, 30, 40, 50, 75, 100, 150, 200, 300, 500, 750]
GROUPS = SIZE_CLASSES + ["all"]

# One hour of driving as a straight-line distance (see Notes)
MAIN_THRESHOLD_MI = NEAR_MILES
THRESHOLDS_MI = [30, MAIN_THRESHOLD_MI, 50]

# Percentiles of the range across draws
LOWER_PERCENTILE = 0.05
UPPER_PERCENTILE = 0.95

# Values of m shown in the report (the full table is in the CSV)
REPORT_M = [1, 2, 3, 5, 7, 8, 10, 20, 50]

PLACES_PATH = Path("../../data/processed/census/place_covariates.csv")
DRAWS_PATH = Path("../../data/processed/census/stratified_sample_draws.csv")
OUTPUT_PATH = Path("../../data/processed/census/stratified_sample_effects.csv")
REPORT_PATH = Path("../../results/reports/compute_stratified_sample_effects_report.txt")


def m_grid(places):
    """
    Return the values of m to study.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with state_abbr and size_class.

    Returns
    -------
    list of int
        M_GRID_FINE and M_GRID_COARSE up to the largest cell, then the size of
        the largest cell itself (where the sample is every place).
    """
    largest_cell = int(places.groupby(["state_abbr", "size_class"]).size().max())
    grid = [m for m in M_GRID_FINE + M_GRID_COARSE if m < largest_cell]
    return grid + [largest_cell]


def summarize_sample(sample):
    """
    Summarize one sample of cities, without weights.

    Parameters
    ----------
    sample : pandas.DataFrame
        Sampled rows of the place covariates table.

    Returns
    -------
    dict
        n_cities, the three medians, income_share_missing, n_ban_cities, and
        the friendly-neighbor counts and share (see Notes).
    """
    row = {
        "n_cities": len(sample),
        "pop_median": sample["pop_est_2025"].median(),
        "density_median": sample["pop_density_per_sq_mi"].median(),
        "income_median": sample["median_hh_income"].median(),  # skips missing
        "income_share_missing": sample["median_hh_income"].isna().mean(),
    }
    ban_cities = sample[sample["state_total_ban"]]
    row["n_ban_cities"] = len(ban_cities)
    for miles in THRESHOLDS_MI:
        # A missing distance (no friendly neighbor) compares as False.
        row[f"n_friendly_within_{miles}mi"] = int(
            (ban_cities["friendly_border_mi"] <= miles).sum()
        )
    row[f"share_friendly_within_{MAIN_THRESHOLD_MI}mi"] = (
        row[f"n_friendly_within_{MAIN_THRESHOLD_MI}mi"] / len(ban_cities)
        if len(ban_cities)
        else float("nan")
    )
    return row


def weighted_estimates(sample):
    """
    Estimate values for all eligible places from one weighted sample.

    Parameters
    ----------
    sample : pandas.DataFrame
        Sampled rows, with a weight column (toolkit.city_sampling).

    Returns
    -------
    dict
        wtd_pop_median, wtd_density_median, wtd_income_median, and
        wtd_share_friendly_within_40mi.
    """
    ban_cities = sample[sample["state_total_ban"]]
    near = ban_cities["friendly_border_mi"] <= MAIN_THRESHOLD_MI
    return {
        "wtd_pop_median": weighted_median(sample["pop_est_2025"], sample["weight"]),
        "wtd_density_median": weighted_median(
            sample["pop_density_per_sq_mi"], sample["weight"]
        ),
        "wtd_income_median": weighted_median(
            sample["median_hh_income"], sample["weight"]
        ),
        f"wtd_share_friendly_within_{MAIN_THRESHOLD_MI}mi": (
            ban_cities.loc[near, "weight"].sum() / ban_cities["weight"].sum()
        ),
    }


def run_draws(places, grid):
    """
    Draw the sample N_DRAWS times and summarize every m and group of each draw.

    Parameters
    ----------
    places : pandas.DataFrame
        The place covariates table, with size_class.
    grid : list of int
        Values of m.

    Returns
    -------
    pandas.DataFrame
        One row per (draw, m_per_cell, group).
    """
    sizes = cell_sizes(places)
    # The number of places in a city's cell depends on neither the draw nor
    # m, so it is counted once here rather than in every pass of the loops.
    places = places.assign(
        cell_size=places.groupby(STRATIFIED_CELLS)["geoid"].transform("size")
    )
    rows = []
    for draw in range(N_DRAWS):
        ordered = add_draw_order(places, seed=draw)
        for m in grid:
            sample = ordered[ordered["draw_order"] <= m]
            # Each sampled city stands for the places of its cell divided by
            # the number sampled from it (toolkit.city_sampling).
            sample = sample.assign(
                weight=sample["cell_size"] / sample["cell_size"].clip(upper=m)
            )
            for group in GROUPS:
                if group == "all":
                    subset = sample
                    n_exhausted = int((sizes <= m).sum().sum())
                    extra = weighted_estimates(subset)
                else:
                    subset = sample[sample["size_class"] == group]
                    n_exhausted = int((sizes[group] <= m).sum())
                    extra = {}
                rows.append(
                    {
                        "draw": draw,
                        "m_per_cell": m,
                        "group": group,
                        **summarize_sample(subset),
                        "n_cells_exhausted": n_exhausted,
                        **extra,
                    }
                )
        if (draw + 1) % 20 == 0:
            print(f"  {draw + 1} of {N_DRAWS} draws")
    return pd.DataFrame(rows)


def summarize_draws(draws):
    """
    Summarize each measure across the draws.

    Parameters
    ----------
    draws : pandas.DataFrame
        Output of run_draws().

    Returns
    -------
    pandas.DataFrame
        One row per (m_per_cell, group, measure), with mean, p05, and p95.
    """
    measures = [c for c in draws.columns if c not in ("draw", "m_per_cell", "group")]
    long = draws.melt(
        id_vars=["m_per_cell", "group"], value_vars=measures, var_name="measure"
    ).dropna(subset="value")
    grouped = long.groupby(["m_per_cell", "group", "measure"], sort=False)["value"]
    table = pd.DataFrame(
        {
            "mean": grouped.mean(),
            "p05": grouped.quantile(LOWER_PERCENTILE),
            "p95": grouped.quantile(UPPER_PERCENTILE),
        }
    ).reset_index()
    # Order the rows by m, then group (small to all), then measure.
    table["group"] = pd.Categorical(table["group"], categories=GROUPS, ordered=True)
    table["measure"] = pd.Categorical(
        table["measure"], categories=measures, ordered=True
    )
    table = table.sort_values(["m_per_cell", "group", "measure"])
    return table.astype({"group": str, "measure": str}).reset_index(drop=True)


def write_report(effects, places, grid):
    """
    Write cell sizes and the summaries at the values of m in REPORT_M.

    Parameters
    ----------
    effects : pandas.DataFrame
        Output of summarize_draws().
    places : pandas.DataFrame
        The place covariates table, with size_class.
    grid : list of int
        Values of m studied.
    """
    sizes = cell_sizes(places)
    class_totals = places.groupby("size_class").agg(
        places=("geoid", "size"), residents=("pop_est_2025", "sum")
    )
    class_totals = class_totals.reindex(SIZE_CLASSES)
    class_totals["share_of_residents"] = (
        class_totals["residents"] / class_totals["residents"].sum()
    ).round(3)

    def table_for(group, measures, decimals):
        """Return a text table of mean [p05, p95] per m for one group."""
        rows = effects[
            (effects["group"] == group)
            & effects["m_per_cell"].isin(REPORT_M)
            & effects["measure"].isin(measures)
        ]
        cells = rows.apply(
            lambda r: (
                f"{r['mean']:,.{decimals[r['measure']]}f} "
                f"[{r['p05']:,.{decimals[r['measure']]}f}, "
                f"{r['p95']:,.{decimals[r['measure']]}f}]"
            ),
            axis=1,
        )
        wide = rows.assign(cell=cells).pivot(
            index="m_per_cell", columns="measure", values="cell"
        )
        return wide[measures].to_string()

    lines = [
        "compute_stratified_sample_effects.py report",
        "",
        f"Eligible places: {len(places):,} in {places['state_abbr'].nunique()} states",
        f"Draws: {N_DRAWS} (seeds 0 to {N_DRAWS - 1}); cells are mean "
        f"[5th, 95th percentile] across draws.",
        f"m (cities per state and size class): {len(grid)} values from "
        f"{grid[0]} to {grid[-1]}",
        "",
        "Size classes (all eligible places):",
        class_totals.to_string(),
        "",
        f"Cells (state x size class): {sizes.size}, of which empty: "
        f"{int((sizes == 0).sum().sum())}",
        "Empty cells: "
        + ", ".join(
            f"{state} {size_class}"
            for size_class in SIZE_CLASSES
            for state in sizes.index[sizes[size_class] == 0]
        ),
        "",
        f"States with fewer than {max(COMPARED_SIZES)} places in a size class:",
        *[
            f"  {size_class}: "
            + ", ".join(
                f"{state} ({count})"
                for state, count in sizes[size_class][
                    sizes[size_class] < max(COMPARED_SIZES)
                ].items()
            )
            for size_class in SIZE_CLASSES
        ],
    ]
    for group in GROUPS:
        lines += [
            "",
            "=" * 78,
            f"Group: {group}",
            "=" * 78,
            "",
            "Sample size and medians over sampled cities (unweighted):",
            table_for(
                group,
                ["n_cities", "n_cells_exhausted", "pop_median", "density_median"],
                {
                    "n_cities": 0,
                    "n_cells_exhausted": 0,
                    "pop_median": 0,
                    "density_median": 0,
                },
            ),
            "",
            table_for(
                group,
                ["income_median", "income_share_missing"],
                {"income_median": 0, "income_share_missing": 3},
            ),
            "",
            "Cities in total-ban states near a friendly state's border:",
            table_for(
                group,
                ["n_ban_cities"]
                + [f"n_friendly_within_{m}mi" for m in THRESHOLDS_MI]
                + [f"share_friendly_within_{MAIN_THRESHOLD_MI}mi"],
                {
                    "n_ban_cities": 0,
                    **{f"n_friendly_within_{m}mi": 1 for m in THRESHOLDS_MI},
                    f"share_friendly_within_{MAIN_THRESHOLD_MI}mi": 3,
                },
            ),
        ]
    near_all = (
        places.loc[places["state_total_ban"], "friendly_border_mi"] <= MAIN_THRESHOLD_MI
    ).mean()
    lines += [
        "",
        "=" * 78,
        "Weighted estimates for all eligible places (group: all)",
        "=" * 78,
        "",
        "True values, computed from every eligible place:",
        f"  median population: {places['pop_est_2025'].median():,.0f}",
        f"  median density: {places['pop_density_per_sq_mi'].median():,.0f}",
        f"  median household income: {places['median_hh_income'].median():,.0f}",
        f"  share of ban-state cities within {MAIN_THRESHOLD_MI} mi: {near_all:.3f}",
        "",
        table_for(
            "all",
            [
                "wtd_pop_median",
                "wtd_density_median",
                "wtd_income_median",
                f"wtd_share_friendly_within_{MAIN_THRESHOLD_MI}mi",
            ],
            {
                "wtd_pop_median": 0,
                "wtd_density_median": 0,
                "wtd_income_median": 0,
                f"wtd_share_friendly_within_{MAIN_THRESHOLD_MI}mi": 3,
            },
        ),
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Run the draws and write the two CSVs and the report.
    """
    places = pd.read_csv(PLACES_PATH, dtype={"geoid": str})
    places["size_class"] = assign_size_class(places["pop_est_2025"])
    grid = m_grid(places)
    print(f"{N_DRAWS} draws x {len(grid)} values of m (1 to {grid[-1]})")

    draws = run_draws(places, grid)

    # At the largest m every draw must be every eligible place.
    last = draws[(draws["m_per_cell"] == grid[-1]) & (draws["group"] == "all")]
    assert (last["n_cities"] == len(places)).all()

    effects = summarize_draws(draws)
    DRAWS_PATH.parent.mkdir(parents=True, exist_ok=True)
    draws.to_csv(DRAWS_PATH, index=False, encoding="utf-8")
    effects.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    write_report(effects, places, grid)
    print(f"Wrote {len(draws):,} rows to {DRAWS_PATH}")
    print(f"Wrote {len(effects):,} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
