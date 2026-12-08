"""
Purpose:
    Build the table of candidate cities for the matched city sample: every Census incorporated
    place in the 50 states and DC, with its 2025 population, everyday name, map point, its
    state's KFF legal environment, and its distance to the nearest supportive state.

Notes:
    Which places:
    - Every SUMLEV 162 row of the Census file. SUMLEV 162 is the Census summary level for an
      incorporated place as a whole (other levels split places by county or are not places).
    - The Census file covers the 50 states and DC only; the script checks that every place's
      state is one of them.
    - Places of every functional status (FUNCSTAT) are kept, and the ones that are not "A"
      (an active government) are flagged so the report can list them:
        - "F" (fictitious): the "(balance)" part of a consolidated city-county, e.g.
          "Nashville-Davidson metropolitan government (balance)". The balance is the city
          minus the separately incorporated towns inside it, and it is the record the Census
          uses to rank cities by size, so it is the record kept. The consolidated whole exists
          only at other summary levels (170/172) and is not used.
        - "S" (statistical): "Urban Honolulu CDP". Hawaii has no incorporated places, and the
          Census lists this census-designated place at SUMLEV 162 in their place. It is kept
          (it is Honolulu as people name it) and flagged unincorporated_cdp.
        - "N" and "B": DC ("Washington city"), Tribune KS, Houma LA, Baton Rouge, and
          Lafayette LA, which are consolidated with or govern alongside a county or parish.
          Kept; record_flag is "ok" because their names and populations need no special care.
    - Places with a population estimate of 0 are kept (the matching never picks them for a
      sample whose smallest anchor has about 10,000 people) and counted in the report.

    Legal environment:
    - Joined from data/processed/kff/kff_state_environments.csv on the two-digit state FIPS
      code; the script stops if a place's state has no KFF row or its Census STNAME differs
      from KFF's state name.

    City names:
    - city_official is the Census NAME, verbatim; city_name is the everyday name from
      toolkit.place_names.clean_city_name (e.g. "Nashville", "Honolulu", "Macon-Bibb
      County" -> "Macon"). Those rules are the matched sample's own copy, so changing them
      cannot change the names select_state_cities.py gives the stratified sample.
    - name_needs_override is True when the cleaned name still contains Census wording
      (toolkit.place_names.has_leftover_wording). Such names are listed in the report;
      build_matched_city_sample.py stops if one is selected, so an override can be added.

    Map points:
    - lat and lon are the Census internal point (INTPTLAT, INTPTLON) of the place in the
      TIGER/Line 2025 places file, joined on GEOID. A place missing from that file keeps
      null coordinates and is listed in the report.

    Distance to the nearest supportive state:
    - miles_to_supportive is the straight-line distance from the place's internal point to
      the nearest state whose KFF environment is "supportive" (toolkit.border_distance), using
      the Census 1:500k cartographic state outlines (clipped to the shoreline, so the distance
      is to land). It is 0 for places in supportive states, or a mile or two for a coastal place
      whose internal point falls just offshore of the simplified outline.
    - It is a stand-in for how far a resident would travel to reach a state where abortion is
      legal: it is not a driving distance, it may cross water or another state, and it ignores
      where clinics are. build_matched_city_sample.py uses it to split cities into near and far.
    - Places with no map point have no distance (null).

    IDs:
    - geoid is STATE + PLACE (7 characters, e.g. "4835000" for Houston); always text, as
      states with FIPS codes 01-09 would lose their leading zero as numbers.

Input:
    - data/raw/census/sub-est2025_<timestamp>.csv (newest), written by
      code/data_collection/download_census_city_populations.py.
    - data/processed/kff/kff_state_environments.csv, written by
      code/cleaning/clean_kff_abortion_status.py.
    - data/raw/census/boundaries/tl_2025_place_<timestamp>.parquet and
      cb_2025_us_state_500k_<timestamp>.parquet (newest of each), written by
      code/data_collection/download_census_boundaries.py.

    Usage (from anywhere):
        uv run python code/cleaning/build_labeled_places.py

Output:
    - data/interim/matched_sample/labeled_places.csv: one row per place (about 19,500), sorted
      by population (largest first) and then geoid, with columns:
        - geoid (str): Census place GEOID, STATE + PLACE FIPS codes; read it as text.
        - state_abbr (str): two-letter USPS state abbreviation.
        - state_name (str): state name.
        - city_official (str): official Census place name (NAME).
        - city_name (str): everyday city name.
        - name_needs_override (bool): see Notes.
        - funcstat (str): Census functional status code (A, F, S, N, or B).
        - record_flag (str): "balance" (consolidated city-county balance),
          "unincorporated_cdp" (census-designated place), or "ok".
        - pop_2025 (int): July 1, 2025 population estimate (POPESTIMATE2025).
        - kff_status (str): KFF's category for the state, verbatim.
        - environment (str): ban, restricted, supportive, or excluded.
        - lat, lon (float): Census internal point, decimal degrees; null if not in TIGER.
        - miles_to_supportive (float): straight-line miles from the internal point to the
          nearest supportive state, to 0.1 mile; about 0 in supportive states; null without a
          point.
    - results/reports/build_labeled_places_report.txt: places and people by environment,
      distances to the nearest supportive state, every place whose FUNCSTAT is not "A", names
      that need an override, and places without a map point.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import geopandas as gpd
import pandas as pd

from toolkit.border_distance import miles_to_states
from toolkit.kff_policy import KFF_ENVIRONMENTS, load_kff_environments
from toolkit.place_names import clean_city_name, has_leftover_wording
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Census codes
SUMLEV_INCORPORATED_PLACE = "162"
FUNCSTAT_ACTIVE = "A"
FUNCSTAT_STATISTICAL = "S"
BALANCE_SUFFIX = "(balance)"

# Distances are measured to the nearest state in this environment.
REFERENCE_ENVIRONMENT = "supportive"

# Paths
CENSUS_DIR = Path("../../data/raw/census")
CENSUS_STEM = "sub-est2025"
CENSUS_SUFFIX = ".csv"
KFF_PATH = Path("../../data/processed/kff/kff_state_environments.csv")
BOUNDARIES_DIR = Path("../../data/raw/census/boundaries")
PLACES_STEM = "tl_2025_place"
PLACES_SUFFIX = ".parquet"
STATES_STEM = "cb_2025_us_state_500k"
OUTPUT_PATH = Path("../../data/interim/matched_sample/labeled_places.csv")
REPORT_PATH = Path("../../results/reports/build_labeled_places_report.txt")

OUTPUT_COLUMNS = [
    "geoid",
    "state_abbr",
    "state_name",
    "city_official",
    "city_name",
    "name_needs_override",
    "funcstat",
    "record_flag",
    "pop_2025",
    "kff_status",
    "environment",
    "lat",
    "lon",
    "miles_to_supportive",
]


def load_census_places(census_path):
    """
    Return every incorporated place (SUMLEV 162) in the Census file.

    Parameters
    ----------
    census_path : pathlib.Path
        The UTF-8 Census CSV.

    Returns
    -------
    pandas.DataFrame
        One row per place with geoid, state_fips, census_state_name, city_official, funcstat,
        and pop_2025.

    Raises
    ------
    ValueError
        If two places share a geoid.
    """
    # Read everything as text so FIPS codes keep their leading zeros.
    census = pd.read_csv(census_path, dtype=str, encoding="utf-8")
    places = census[census["SUMLEV"] == SUMLEV_INCORPORATED_PLACE]
    places = pd.DataFrame(
        {
            "geoid": places["STATE"] + places["PLACE"],
            "state_fips": places["STATE"],
            "census_state_name": places["STNAME"],
            "city_official": places["NAME"],
            "funcstat": places["FUNCSTAT"],
            "pop_2025": places["POPESTIMATE2025"].astype(int),
        }
    )
    if places["geoid"].duplicated().any():
        raise ValueError("STATE + PLACE geoids are not unique among SUMLEV 162 rows")
    return places


def record_flag(row):
    """
    Return the record flag of a place (see Notes).

    Parameters
    ----------
    row : pandas.Series
        A place, with city_official and funcstat.

    Returns
    -------
    str
        "balance", "unincorporated_cdp", or "ok".
    """
    if row["city_official"].endswith(BALANCE_SUFFIX):
        return "balance"
    if row["funcstat"] == FUNCSTAT_STATISTICAL:
        return "unincorporated_cdp"
    return "ok"


def label_places(places, kff, points, outlines):
    """
    Add the legal environment, everyday name, record flag, map point, and distance to the
    nearest supportive state to each place.

    Parameters
    ----------
    places : pandas.DataFrame
        Output of load_census_places().
    kff : pandas.DataFrame
        Output of toolkit.kff_policy.load_kff_environments().
    points : pandas.DataFrame
        TIGER places with GEOID, INTPTLAT, and INTPTLON.
    outlines : geopandas.GeoDataFrame
        Census cartographic state outlines with STATEFP.

    Returns
    -------
    pandas.DataFrame
        Columns OUTPUT_COLUMNS, sorted by population (largest first) and then geoid.

    Raises
    ------
    ValueError
        If a place's state is not in the KFF file or is named differently there.
    """
    states = kff.reset_index()[
        ["state_fips", "state_abbr", "state_name", "kff_status", "environment"]
    ]
    labeled = places.merge(states, on="state_fips", how="left", validate="many_to_one")
    unmatched = labeled[labeled["environment"].isna()]
    if not unmatched.empty:
        raise ValueError(
            f"Places in states missing from the KFF file: {sorted(unmatched['census_state_name'].unique())}"
        )
    renamed = labeled[labeled["census_state_name"] != labeled["state_name"]]
    if not renamed.empty:
        raise ValueError(
            f"Census and KFF state names differ: {renamed[['census_state_name', 'state_name']].drop_duplicates()}"
        )

    labeled["city_name"] = labeled["city_official"].map(clean_city_name)
    labeled["name_needs_override"] = labeled["city_name"].map(has_leftover_wording)
    labeled["record_flag"] = labeled.apply(record_flag, axis=1)

    points = pd.DataFrame(
        {
            "geoid": points["GEOID"],
            "lat": points["INTPTLAT"].astype(float),
            "lon": points["INTPTLON"].astype(float),
        }
    )
    labeled = labeled.merge(points, on="geoid", how="left", validate="one_to_one")
    supportive = kff.loc[kff["environment"] == REFERENCE_ENVIRONMENT, "state_fips"]
    labeled["miles_to_supportive"] = miles_to_states(
        labeled["lat"], labeled["lon"], outlines, supportive
    ).round(1)
    labeled = labeled.sort_values(["pop_2025", "geoid"], ascending=[False, True])
    return labeled.reset_index(drop=True)[OUTPUT_COLUMNS]


def write_report(labeled, census_path, places_path, states_path):
    """
    Write counts by environment and every record that needs a human look.

    Parameters
    ----------
    labeled : pandas.DataFrame
        Output of label_places().
    census_path, places_path, states_path : pathlib.Path
        The Census population, TIGER places, and state outline files used.
    """
    summary = (
        labeled.assign(ge_10k=labeled["pop_2025"] >= 10_000)
        .groupby("environment")
        .agg(
            states=("state_abbr", "nunique"),
            places=("geoid", "size"),
            places_10k_plus=("ge_10k", "sum"),
            people=("pop_2025", "sum"),
            largest_place=("pop_2025", "max"),
        )
        .reindex(KFF_ENVIRONMENTS)
    )
    show = [
        "geoid",
        "state_abbr",
        "city_official",
        "city_name",
        "funcstat",
        "record_flag",
        "pop_2025",
        "environment",
    ]
    not_active = labeled[labeled["funcstat"] != FUNCSTAT_ACTIVE]
    overrides = labeled[labeled["name_needs_override"]]
    no_point = labeled[labeled["lat"].isna()]
    big = labeled[labeled["pop_2025"] >= 10_000]
    distances = (
        big.groupby("environment")["miles_to_supportive"]
        .describe(percentiles=[0.1, 0.25, 0.5, 0.75])
        .reindex(KFF_ENVIRONMENTS)
        .round(1)
    )
    lines = [
        "build_labeled_places.py report",
        "",
        f"Census file: {census_path.name}",
        f"TIGER places file: {places_path.name}",
        f"State outlines file: {states_path.name}",
        f"Places (SUMLEV {SUMLEV_INCORPORATED_PLACE}): {len(labeled):,} in {labeled['state_abbr'].nunique()} states and DC",
        f"Places with a population estimate of 0: {(labeled['pop_2025'] == 0).sum()}",
        "",
        "By legal environment:",
        summary.to_string(),
        "",
        f"Miles to the nearest {REFERENCE_ENVIRONMENT} state, places with >= 10,000 people "
        "(straight line from the internal point; 0 inside one):",
        distances.to_string(),
        "",
        f"Places whose FUNCSTAT is not {FUNCSTAT_ACTIVE} ({len(not_active)}; see the script Notes):",
        not_active[show].to_string(index=False),
        "",
        f"Cleaned names that still contain Census wording ({len(overrides)}; add it to "
        "CITY_NAME_OVERRIDES in toolkit/place_names.py if one is selected):",
        overrides[show].to_string(index=False) if not overrides.empty else "  none",
        "",
        f"Places with no TIGER internal point ({len(no_point)}):",
        no_point[show].to_string(index=False) if not no_point.empty else "  none",
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Label every place and write the CSV and report.
    """
    census_path = latest_download(CENSUS_DIR, CENSUS_STEM, CENSUS_SUFFIX)
    places_path = latest_download(BOUNDARIES_DIR, PLACES_STEM, PLACES_SUFFIX)
    states_path = latest_download(BOUNDARIES_DIR, STATES_STEM, PLACES_SUFFIX)
    print(f"Reading {census_path}, {places_path}, {states_path}, and {KFF_PATH}")

    places = load_census_places(census_path)
    kff = load_kff_environments(KFF_PATH)
    points = pd.read_parquet(places_path, columns=["GEOID", "INTPTLAT", "INTPTLON"])
    outlines = gpd.read_parquet(states_path)
    labeled = label_places(places, kff, points, outlines)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    labeled.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    write_report(labeled, census_path, places_path, states_path)
    print(f"Wrote {len(labeled):,} places to {OUTPUT_PATH}")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
