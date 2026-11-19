"""
Purpose:
    Build one table of every eligible city (incorporated place) in the 50
    states, with the variables we use to describe a sample of cities:
    population, population density, median household income, and distance to
    a "friendly" neighboring state.

Notes:
    Eligible places:
    - Incorporated places only (SUMLEV 162), DC excluded, and places with a
      2025 population estimate below MIN_POPULATION (1) excluded: a few places
      have an estimate of 0. These are the places the city sample is drawn
      from (code/cleaning/sample_cities_stratified.py).

    Every variable is matched on the 7-character Census place GEOID (state FIPS
    + place FIPS), an exact match. No place is mapped to a county, and no
    place name is matched.

    Rurality: population density.
    - pop_density_per_sq_mi = pop_est_2025 / land area, with land area (ALAND)
      from the Census 2025 TIGER/Line places file. Both use legal boundaries as
      of January 1, 2025.
    - Density is not an official urban/rural classification. The standard
      classifications are defined for counties, and we do not map places to
      counties. Density is continuous and available for every place.

    Income: median household income.
    - ACS 2020-2024 5-year estimate, table B19013, in 2024 dollars.
    - The Census does not publish a median for places with too few sampled
      households (estimate code -666666666). These are missing here, with
      income_missing_reason = "suppressed". They are not filled in.
    - Places incorporated too recently to be in the ACS file are missing with
      income_missing_reason = "not_in_acs".
    - The Census reports medians above $250,000 as 250,001 and below $2,500 as
      2,499. These values are kept and flagged (median_hh_income_capped), as
      they are still informative about rank. Their margin of error is not
      published.
    - Margins of error are large for small places; median_hh_income_moe (90%
      confidence level) is kept so this can be judged.

    Friendly neighbor distance (cities in total-ban states only):
    - A ban state is a state with total_ban = True in the Guttmacher data.
    - A friendly state is a state that (a) shares a land border with the ban
      state (border_type "land" in state_neighbors.csv, so the Four Corners
      point contacts do not count), and (b) is neither a total-ban state nor in
      Guttmacher's "most restrictive" category (toolkit.state_policy).
    - friendly_border_km is the distance from the city's Census internal
      point to the nearest point of the nearest friendly state. The nearest
      point on each friendly state's outline (Census 1:500k cartographic
      boundary) is found in the Conus Albers projection (EPSG:5070); the
      distance to that point is then the geodesic distance on the WGS84
      ellipsoid, as elsewhere in this project. (Alaska and Hawaii are not ban
      states, so the contiguous-US projection covers every case.)
    - This is the straight-line distance to the state border, not the driving
      distance to a clinic. The analysis script turns it into a rough "within
      one hour's drive" flag.
    - It is null for cities in states without a total ban (not applicable) and
      for cities in ban states that have no friendly neighbor (e.g. every
      state Louisiana touches is "most restrictive").

Input:
    - data/raw/census/sub-est2025_<timestamp>.csv (newest): 2025 population
      estimates, from code/data_collection/download_census_city_populations.py.
    - data/raw/census/boundaries/tl_2025_place_<timestamp>.parquet (newest):
      place land areas and internal points, and
      data/raw/census/boundaries/cb_2025_us_state_500k_<timestamp>.parquet
      (newest): state outlines; both from
      code/data_collection/download_census_boundaries.py.
    - data/raw/census/acs/acsdt5y2024-b19013_<timestamp>.dat (newest): median
      household income, from code/data_collection/download_acs_place_income.py.
    - data/processed/guttmacher/guttmacher_state_categories.csv, from
      code/cleaning/clean_guttmacher.py.
    - data/processed/census/state_neighbors.csv, from
      code/cleaning/build_state_neighbors.py.

    Usage (from anywhere):
        uv run python code/cleaning/build_place_covariates.py

Output:
    - data/processed/census/place_covariates.csv: one row per eligible place,
      sorted by state and then by population (largest first), with columns:
        - geoid (str): Census place GEOID (7 characters); read it as text.
        - state (str): state name.
        - state_abbr (str): two-letter USPS state abbreviation.
        - city_official (str): official Census place name.
        - pop_est_2025 (int): July 1, 2025 population estimate.
        - land_area_sq_mi (float): land area, square miles.
        - pop_density_per_sq_mi (float): pop_est_2025 / land_area_sq_mi.
        - median_hh_income (float): median household income, 2024 dollars;
          null if missing.
        - median_hh_income_moe (float): its margin of error; null if missing
          or not published.
        - median_hh_income_capped (bool): the median is the Census's top code
          (250,001) or bottom code (2,499).
        - income_missing_reason (str): "suppressed", "not_in_acs", or empty.
        - state_environment_type (str): the state's Guttmacher category.
        - state_total_ban (bool): the state has a total ban.
        - nearest_friendly_state (str): abbreviation of the nearest friendly
          state; null if not applicable or none.
        - friendly_border_km (float): distance to that state's border, km.
        - friendly_border_mi (float): the same distance in miles.
    - results/reports/build_place_covariates_report.txt: files used, row
      counts, places per state, missing values, and the friendly states of
      each ban state.

Author: Matthew DeVerna
"""

import os
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import us
from pyproj import Geod, Transformer
from shapely.geometry import Point
from shapely.ops import nearest_points

from toolkit.state_policy import (
    UNFRIENDLY_ENVIRONMENT_TYPES,
    friendly_neighbors,
    load_state_policy,
)
from toolkit.utils import km_to_miles, latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Eligibility
SUMLEV_INCORPORATED_PLACE = "162"
EXCLUDED_STATES = {"District of Columbia"}
MIN_POPULATION = 1


# ACS codes
ACS_PLACE_PREFIX = "1600000US"  # GEO_ID prefix of place rows
ACS_TOP_CODE = 250001  # "250,000+"
ACS_BOTTOM_CODE = 2499  # "2,500-"

# Units and geodesy
SQ_M_PER_SQ_MI = 1609.344**2
BOUNDARY_CRS = "EPSG:4269"  # NAD83, the CRS of the Census boundary files
PROJECTED_CRS = "EPSG:5070"  # Conus Albers, meters
GEOD = Geod(ellps="WGS84")

# Paths
CENSUS_DIR = Path("../../data/raw/census")
BOUNDARIES_DIR = CENSUS_DIR / "boundaries"
ACS_DIR = CENSUS_DIR / "acs"
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
NEIGHBORS_PATH = Path("../../data/processed/census/state_neighbors.csv")
OUTPUT_PATH = Path("../../data/processed/census/place_covariates.csv")
REPORT_PATH = Path("../../results/reports/build_place_covariates_report.txt")

OUTPUT_COLUMNS = [
    "geoid",
    "state",
    "state_abbr",
    "city_official",
    "pop_est_2025",
    "land_area_sq_mi",
    "pop_density_per_sq_mi",
    "median_hh_income",
    "median_hh_income_moe",
    "median_hh_income_capped",
    "income_missing_reason",
    "state_environment_type",
    "state_total_ban",
    "nearest_friendly_state",
    "friendly_border_km",
    "friendly_border_mi",
]


def load_places(census_path):
    """
    Load the eligible incorporated places from the Census population file.

    Parameters
    ----------
    census_path : pathlib.Path
        The UTF-8 Census population estimates CSV.

    Returns
    -------
    pandas.DataFrame
        One row per eligible place, with geoid, state, state_abbr,
        city_official, and pop_est_2025.
    """
    # Read everything as text so FIPS codes keep their leading zeros
    census = pd.read_csv(census_path, dtype=str, encoding="utf-8")
    census = census[census["SUMLEV"] == SUMLEV_INCORPORATED_PLACE]
    places = pd.DataFrame(
        {
            "geoid": census["STATE"] + census["PLACE"],
            "state": census["STNAME"],
            # The state's two-digit FIPS code is an exact key in `us`.
            "state_abbr": census["STATE"].map(lambda fips: us.states.lookup(fips).abbr),
            "city_official": census["NAME"],
            "pop_est_2025": census["POPESTIMATE2025"].astype(int),
        }
    )
    if places["geoid"].duplicated().any():
        sys.exit("STATE + PLACE geoids are not unique")
    eligible = ~places["state"].isin(EXCLUDED_STATES) & (
        places["pop_est_2025"] >= MIN_POPULATION
    )
    return places[eligible].reset_index(drop=True)


def add_density(places, boundaries):
    """
    Add land area, population density, and the internal point of each place.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with geoid and pop_est_2025.
    boundaries : pandas.DataFrame
        The TIGER/Line places file (GEOID, ALAND, INTPTLAT, INTPTLON).

    Returns
    -------
    pandas.DataFrame
        places with land_area_sq_mi, pop_density_per_sq_mi, intpt_lat, and
        intpt_lon (the last two are used for distances and then dropped).
    """
    boundaries = pd.DataFrame(
        {
            "geoid": boundaries["GEOID"],
            "land_area_sq_mi": boundaries["ALAND"].astype(float) / SQ_M_PER_SQ_MI,
            "intpt_lat": boundaries["INTPTLAT"].astype(float),
            "intpt_lon": boundaries["INTPTLON"].astype(float),
        }
    )
    places = places.merge(boundaries, on="geoid", how="left", validate="one_to_one")
    if places["land_area_sq_mi"].isna().any() or (places["land_area_sq_mi"] <= 0).any():
        sys.exit("A place has no boundary or no land area")
    places["pop_density_per_sq_mi"] = places["pop_est_2025"] / places["land_area_sq_mi"]
    return places


def add_income(places, acs_path):
    """
    Add the ACS median household income of each place.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with geoid.
    acs_path : pathlib.Path
        The ACS B19013 table-based summary file.

    Returns
    -------
    pandas.DataFrame
        places with median_hh_income, median_hh_income_moe,
        median_hh_income_capped, and income_missing_reason.
    """
    acs = pd.read_csv(acs_path, sep="|", dtype=str)
    acs = acs[acs["GEO_ID"].str.startswith(ACS_PLACE_PREFIX)]
    acs = pd.DataFrame(
        {
            "geoid": acs["GEO_ID"].str[len(ACS_PLACE_PREFIX) :],
            "median_hh_income": acs["B19013_E001"].astype(float),
            "median_hh_income_moe": acs["B19013_M001"].astype(float),
            "in_acs": True,
        }
    )
    places = places.merge(acs, on="geoid", how="left", validate="one_to_one")
    in_acs = places.pop("in_acs").eq(True)

    # Every special code the Census writes in place of a number is negative
    # (-666666666: no estimate; -222222222 / -333333333: no margin of error).
    suppressed = in_acs & (places["median_hh_income"] < 0)
    places.loc[places["median_hh_income"] < 0, "median_hh_income"] = float("nan")
    places.loc[places["median_hh_income_moe"] < 0, "median_hh_income_moe"] = float(
        "nan"
    )

    places["median_hh_income_capped"] = places["median_hh_income"].isin(
        [ACS_TOP_CODE, ACS_BOTTOM_CODE]
    )
    places["income_missing_reason"] = ""
    places.loc[suppressed, "income_missing_reason"] = "suppressed"
    places.loc[~in_acs, "income_missing_reason"] = "not_in_acs"
    return places


def add_friendly_distance(places, policy, friendly, state_outlines):
    """
    Add the distance from each ban-state city to the nearest friendly state.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with state_abbr, intpt_lat, and intpt_lon.
    policy : pandas.DataFrame
        Output of toolkit.state_policy.load_state_policy().
    friendly : dict
        Output of toolkit.state_policy.friendly_neighbors().
    state_outlines : geopandas.GeoDataFrame
        The 1:500k state outlines (STUSPS, geometry).

    Returns
    -------
    pandas.DataFrame
        places with state_environment_type, state_total_ban,
        nearest_friendly_state, friendly_border_km, and friendly_border_mi.
    """
    places = places.copy()
    places["state_environment_type"] = places["state_abbr"].map(
        policy["environment_type"]
    )
    places["state_total_ban"] = places["state_abbr"].map(policy["total_ban"])

    # Nearest points are found on a flat (projected) map; the distance to the
    # nearest point is then measured on the ellipsoid.
    outlines = state_outlines.to_crs(PROJECTED_CRS).set_index("STUSPS").geometry
    to_projected = Transformer.from_crs(BOUNDARY_CRS, PROJECTED_CRS, always_xy=True)
    to_lonlat = Transformer.from_crs(PROJECTED_CRS, BOUNDARY_CRS, always_xy=True)

    nearest_state, nearest_km = {}, {}
    ban_cities = places[places["state_total_ban"]]
    for row in ban_cities.itertuples():
        city = Point(to_projected.transform(row.intpt_lon, row.intpt_lat))
        for neighbor in friendly[row.state_abbr]:
            border_point = nearest_points(city, outlines[neighbor])[1]
            lon, lat = to_lonlat.transform(border_point.x, border_point.y)
            _, _, meters = GEOD.inv(row.intpt_lon, row.intpt_lat, lon, lat)
            if row.Index not in nearest_km or meters / 1000 < nearest_km[row.Index]:
                nearest_state[row.Index] = neighbor
                nearest_km[row.Index] = meters / 1000

    places["nearest_friendly_state"] = pd.Series(nearest_state, dtype="object")
    places["friendly_border_km"] = pd.Series(nearest_km, dtype="float64")
    places["friendly_border_mi"] = km_to_miles(places["friendly_border_km"])
    return places


def write_report(places, friendly, input_paths, name_mismatches):
    """
    Write the summary report.

    Parameters
    ----------
    places : pandas.DataFrame
        The output table.
    friendly : dict
        Output of toolkit.state_policy.friendly_neighbors().
    input_paths : list of pathlib.Path
        The timestamped input files used.
    name_mismatches : pandas.DataFrame
        Places whose name differs between the population and boundary files.
    """
    per_state = places.groupby("state")["geoid"].size().sort_values()
    ban = places[places["state_total_ban"]]
    missing_income = places["median_hh_income"].isna()
    lines = [
        "build_place_covariates.py report",
        "",
        "Input files:",
        *[f"  {path.name}" for path in input_paths],
        "",
        f"Eligible places: {len(places):,} in {places['state'].nunique()} states",
        "",
        "Places per state (fewest first):",
        per_state.to_string(),
        "",
        "Population density (people per square mile of land):",
        places["pop_density_per_sq_mi"].describe().round(1).to_string(),
        "",
        "Median household income (2024 dollars):",
        places["median_hh_income"].describe().round(0).to_string(),
        f"Missing: {missing_income.sum():,} of {len(places):,} "
        f"({missing_income.mean():.1%})",
        places.loc[missing_income, "income_missing_reason"].value_counts().to_string(),
        f"Top- or bottom-coded: {places['median_hh_income_capped'].sum():,}",
        "",
        "Places whose name differs between the population and boundary files:",
        name_mismatches.to_string(index=False) if len(name_mismatches) else "  none",
        "",
        "Total-ban states and their friendly neighbors (land border, no total "
        f"ban, not {sorted(UNFRIENDLY_ENVIRONMENT_TYPES)}):",
        *[
            f"  {state}: {', '.join(neighbors) if neighbors else 'none'}"
            for state, neighbors in friendly.items()
        ],
        "",
        f"Cities in total-ban states: {len(ban):,}",
        f"  with a friendly neighbor: {ban['friendly_border_km'].notna().sum():,}",
        "Distance to the nearest friendly state's border, miles:",
        ban["friendly_border_mi"].describe().round(1).to_string(),
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build the table, check it, and write the CSV and report.
    """
    census_path = latest_download(CENSUS_DIR, "sub-est2025", ".csv")
    places_path = latest_download(BOUNDARIES_DIR, "tl_2025_place", ".parquet")
    states_path = latest_download(BOUNDARIES_DIR, "cb_2025_us_state_500k", ".parquet")
    acs_path = latest_download(ACS_DIR, "acsdt5y2024-b19013", ".dat")

    places = load_places(census_path)
    print(f"Eligible places: {len(places):,}")

    boundaries = gpd.read_parquet(places_path)
    places = add_density(places, boundaries)
    names = places.merge(
        boundaries[["GEOID", "NAMELSAD"]], left_on="geoid", right_on="GEOID"
    )
    name_mismatches = names.loc[
        names["city_official"] != names["NAMELSAD"],
        ["geoid", "state_abbr", "city_official", "NAMELSAD"],
    ]

    places = add_income(places, acs_path)

    try:
        policy = load_state_policy(GUTTMACHER_PATH)
    except ValueError as error:
        sys.exit(str(error))
    friendly = friendly_neighbors(policy, NEIGHBORS_PATH)
    places = add_friendly_distance(
        places, policy, friendly, gpd.read_parquet(states_path)
    )

    places = places.sort_values(
        ["state", "pop_est_2025", "geoid"], ascending=[True, False, True]
    )[OUTPUT_COLUMNS]
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    places.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    write_report(
        places,
        friendly,
        [census_path, places_path, states_path, acs_path],
        name_mismatches,
    )
    print(f"Wrote {len(places):,} places to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
