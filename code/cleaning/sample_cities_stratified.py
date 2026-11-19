"""
Purpose:
    Draw the size-stratified random sample of cities: in every state,
    M_PER_CELL cities at random from each of three population size classes.

Notes:
    The design:
    - Eligible places are the rows of place_covariates.csv: every
      incorporated place in the 50 states with a 2025 population of at least 1
      (see code/cleaning/build_place_covariates.py).
    - Each place is put in a size class by its 2025 population, the same in
      every state (toolkit.city_sampling): small (fewer than 2,500 people),
      medium (2,500 to 49,999), or large (50,000 or more).
    - A cell is one size class in one state. M_PER_CELL places are drawn at
      random, without replacement, from every cell. A cell with fewer places
      contributes all of them, and an empty cell contributes none (e.g.
      Vermont has no large place). The report lists both.

    Reproducibility:
    - The draw uses a fixed seed (toolkit.city_sampling.SAMPLE_SEED), so the
      script always selects the same cities from the same input. The seed is
      an arbitrary number (the date the design was chosen, 2026-11-18); it was
      fixed before looking at any draw, and must not be changed to get a
      "better" sample.
    - draw_order is each place's position in the random order of its cell.
      Raising M_PER_CELL keeps every city already selected and adds the next
      ones in that order.

    Weights:
    - weight is the number of eligible places a sampled city stands for:
      the number of places in its cell divided by the number sampled from it.
      Use it to estimate values for all eligible places. To estimate values
      for the people living in them, multiply it by the city's population.

    This file has no everyday city names for the audit queries; the script
    that writes the messages must add them (as
    code/cleaning/select_state_cities.py does for the earlier sample).

Input:
    - data/processed/census/place_covariates.csv, written by
      code/cleaning/build_place_covariates.py.
    - data/raw/census/boundaries/tl_2025_place_<timestamp>.parquet (newest),
      written by code/data_collection/download_census_boundaries.py; used for
      each city's Census internal point.

    Usage (from anywhere):
        uv run python code/cleaning/sample_cities_stratified.py

Output:
    - data/processed/census/stratified_city_sample.csv: one row per sampled
      city, sorted by state, size class (small to large), and draw order,
      with the columns of place_covariates.csv (see that script) and:
        - size_class (str): "small", "medium", or "large".
        - draw_order (int): position in the random order of its cell.
        - cell_size (int): eligible places in the city's cell.
        - weight (float): cell_size / cities sampled from the cell.
        - intpt_lat, intpt_lon (float): the Census internal point, decimal
          degrees (NAD83).
    - data/processed/census/city_draw_order.csv: one row per eligible place
      (not only the sampled ones), sorted by geoid, with the same columns
      except weight. The sample of m cities per cell, for any m, is the rows
      with draw_order <= m; scripts that compare sample sizes read this file
      rather than drawing again.
    - results/reports/sample_cities_stratified_report.txt: the seed, counts
      by size class, cells with fewer than M_PER_CELL places, and the sampled
      cities.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import geopandas as gpd
import pandas as pd

from toolkit.city_sampling import (
    HEADLINE_SIZE,
    SAMPLE_SEED,
    SIZE_CLASSES,
    add_draw_order,
    add_sampling_weights,
    assign_size_class,
    cell_sizes,
)
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
M_PER_CELL = HEADLINE_SIZE  # cities drawn per state and size class

PLACES_PATH = Path("../../data/processed/census/place_covariates.csv")
BOUNDARIES_DIR = Path("../../data/raw/census/boundaries")
OUTPUT_PATH = Path("../../data/processed/census/stratified_city_sample.csv")
DRAW_ORDER_PATH = Path("../../data/processed/census/city_draw_order.csv")
REPORT_PATH = Path("../../results/reports/sample_cities_stratified_report.txt")


def draw_sample(places):
    """
    Put every eligible place in its cell's random order and add the weights.

    Parameters
    ----------
    places : pandas.DataFrame
        The place covariates table.

    Returns
    -------
    pandas.DataFrame
        Every eligible place, with size_class, draw_order, cell_size, and
        weight (for a sample of M_PER_CELL per cell). The sample is the rows
        with draw_order <= M_PER_CELL.
    """
    places = places.copy()
    places["size_class"] = assign_size_class(places["pop_est_2025"])
    ordered = add_draw_order(places, seed=SAMPLE_SEED)
    # Weights need every eligible place, so add them before keeping the sample.
    ordered = add_sampling_weights(ordered, M_PER_CELL)
    return ordered


def add_internal_points(sample, boundaries):
    """
    Add each place's Census internal point.

    Parameters
    ----------
    sample : pandas.DataFrame
        Rows of places, with geoid.
    boundaries : pandas.DataFrame
        The TIGER/Line places file (GEOID, INTPTLAT, INTPTLON).

    Returns
    -------
    pandas.DataFrame
        sample with intpt_lat and intpt_lon.
    """
    points = pd.DataFrame(
        {
            "geoid": boundaries["GEOID"],
            "intpt_lat": boundaries["INTPTLAT"].astype(float),
            "intpt_lon": boundaries["INTPTLON"].astype(float),
        }
    )
    return sample.merge(points, on="geoid", how="left", validate="one_to_one")


def write_report(sample, places):
    """
    Write the seed, counts, short cells, and the sampled cities.

    Parameters
    ----------
    sample : pandas.DataFrame
        The output table.
    places : pandas.DataFrame
        The place covariates table.
    """
    places = places.assign(size_class=assign_size_class(places["pop_est_2025"]))
    sizes = cell_sizes(places)
    short = [
        f"  {state} {size_class}: {sizes.loc[state, size_class]}"
        for size_class in SIZE_CLASSES
        for state in sizes.index
        if sizes.loc[state, size_class] < M_PER_CELL
    ]
    per_class = sample.groupby("size_class").agg(
        cities=("geoid", "size"),
        states=("state_abbr", "nunique"),
        smallest=("pop_est_2025", "min"),
        median=("pop_est_2025", "median"),
        largest=("pop_est_2025", "max"),
    )
    lines = [
        "sample_cities_stratified.py report",
        "",
        f"Cities per state and size class: {M_PER_CELL}",
        f"Seed: {SAMPLE_SEED}",
        f"Eligible places: {len(places):,}",
        f"Sampled cities: {len(sample):,} in {sample['state_abbr'].nunique()} states",
        "",
        "By size class (population of the sampled cities):",
        per_class.reindex(SIZE_CLASSES).to_string(),
        "",
        f"Cells with fewer than {M_PER_CELL} places (all of them are sampled):",
        *short,
        "",
        "Sampled cities:",
        sample[
            [
                "state_abbr",
                "size_class",
                "draw_order",
                "geoid",
                "city_official",
                "pop_est_2025",
                "weight",
            ]
        ]
        .round({"weight": 2})
        .to_string(index=False),
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Draw the sample and write the CSV and report.
    """
    places = pd.read_csv(PLACES_PATH, dtype={"geoid": str})
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    boundaries = gpd.read_parquet(
        latest_download(BOUNDARIES_DIR, "tl_2025_place", ".parquet")
    )
    ordered = add_internal_points(draw_sample(places), boundaries)
    # The weight depends on the sample size, so it is left out of the file
    # that serves every size.
    ordered.drop(columns="weight").to_csv(DRAW_ORDER_PATH, index=False, encoding="utf-8")
    sample = ordered[ordered["draw_order"] <= M_PER_CELL]

    # Sort by state, then size class from small to large, then draw order.
    class_position = sample["size_class"].map(SIZE_CLASSES.index)
    sample = (
        sample.assign(_class_position=class_position)
        .sort_values(["state", "_class_position", "draw_order"])
        .drop(columns="_class_position")
        .reset_index(drop=True)
    )
    # The weights of a sample add up to the number of eligible places.
    assert round(sample["weight"].sum()) == len(places)

    sample.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    write_report(sample, places)
    print(f"Wrote {len(sample):,} cities to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
