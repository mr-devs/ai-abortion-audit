"""
Purpose:
    Build the matched-sample explorer, a self-contained HTML page for exploring the 30 matched
    sets of cities (one per KFF legal environment, matched on population; half near a
    supportive state and half far from one): a step-by-step account of how they were chosen,
    written for a reader new to the procedure, the sets, how close each match is, how the
    anchors were chosen and paired, where the cities are, which states supply them, how
    per-state caps change the sample, and the data issues behind it.

Notes:
    - The page computes no results. Every sample it shows was built by
      code/cleaning/build_matched_city_sample.py, one per cap in sample_design.json; a cap
      selector switches between them. The match-quality and state-concentration summaries come
      from toolkit.matched_sampling, the same functions the report uses, so the page and
      results/reports/matched_city_sample_report.txt agree.
    - The page is built with toolkit.page_templates.render_template: the template inlines the
      shared pilot-scenarios styles and helpers and the vendored D3, and the data is embedded
      as window.PAGE_DATA, so the file opens offline with no server.
    - State outlines are the Census 1:500k state boundaries simplified with
      toolkit.page_geometry.simplified_multipolygon (SIMPLIFY_DEGREES, MIN_PART_SQ_DEGREES,
      COORD_DECIMALS), the same settings as the city-sample explorer.
    - Tables are sent as {"columns": [...], "rows": [[...], ...]} to keep the page small.
      Missing values become null; the build stops on NaN (render_template refuses it).
    - The "How it works" tab walks a newcomer through the procedure. For its matching example,
      the builder lists, for every set of the uncapped sample, the places closest in population
      to the anchor in each matched environment (at least N_CANDIDATES, and always through the
      one chosen), with the set that took each one. It ranks them the way
      toolkit.matched_sampling.match_sets does (absolute population difference, then GEOID)
      and stops if the chosen city is not the first one no earlier set had taken, so the
      example cannot drift from the sample. In the environments that must share the anchor's
      band (sample_design.json must_share), only places in that band are listed.
    - For the distance step, the page gets every place with at least min_pop people in the
      anchor environment and the must_share environments, with its distance to the nearest
      supportive state and its band (near, middle, far), computed from miles_to_supportive
      with the thresholds in sample_design.json, as the build script does.
    - The distance map also draws three guides, computed here the way
      toolkit.border_distance measures distance (straight line in its DISTANCE_CRS to the union
      of the supportive states' outlines): the area within near_miles of a supportive state and
      the line at far_miles, both clipped to the anchor and must_share environments' states,
      and the state lines those states share with a supportive state ("friendly borders"). A
      place is near exactly when its point falls inside the shaded area. Shapes are simplified
      for the page (GUIDE_SIMPLIFY_DEGREES), so the shading can be off by a mile or two at its
      edge.
    - The page has no build date, so rebuilding from the same inputs gives the same file.

Input:
    - data/processed/matched_sample/ (matched_city_sets_variants.csv, anchor_selection.csv,
      anchor_slices.csv, anchor_pairs.csv, anchor_environment_tests.csv, sample_design.json),
      written by
      code/cleaning/build_matched_city_sample.py.
    - data/interim/matched_sample/labeled_places.csv, written by
      code/cleaning/build_labeled_places.py.
    - data/processed/kff/kff_state_environments.csv, written by
      code/cleaning/clean_kff_abortion_status.py.
    - data/raw/census/boundaries/cb_2025_us_state_500k_<timestamp>.parquet (newest), written
      by code/data_collection/download_census_boundaries.py.
    - code/generate_figures/templates/matched-sample/explorer.html, the page template.

    Usage (from anywhere):
        uv run python code/generate_figures/build_matched_sample_explorer.py

Output:
    - results/figures/interactive/matched-sample/matched_sample_explorer.html: the page.
    - results/reports/build_matched_sample_explorer_report.txt: what the page holds (counts of
      sets, pairs, cities, caps, pool cities, distance-map places, states, and
      matching-example candidates) and the page size.

Author: Matthew DeVerna
"""

import json
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import MultiLineString, line_merge

from toolkit.border_distance import DISTANCE_CRS, METERS_PER_MILE
from toolkit.kff_policy import KFF_ENVIRONMENTS, load_kff_environments
from toolkit.matched_sampling import (
    SAMPLE_ENVIRONMENTS,
    match_quality,
    state_concentration,
)
from toolkit.page_geometry import simplified_multipolygon
from toolkit.page_templates import render_template
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Paths
SAMPLE_DIR = Path("../../data/processed/matched_sample")
VARIANTS_PATH = SAMPLE_DIR / "matched_city_sets_variants.csv"
POOL_PATH = SAMPLE_DIR / "anchor_selection.csv"
SLICES_PATH = SAMPLE_DIR / "anchor_slices.csv"
PAIRS_PATH = SAMPLE_DIR / "anchor_pairs.csv"
TESTS_PATH = SAMPLE_DIR / "anchor_environment_tests.csv"
DESIGN_PATH = SAMPLE_DIR / "sample_design.json"
PLACES_PATH = Path("../../data/interim/matched_sample/labeled_places.csv")
KFF_PATH = Path("../../data/processed/kff/kff_state_environments.csv")
BOUNDARIES_DIR = Path("../../data/raw/census/boundaries")
TEMPLATES_DIR = Path("templates")
TEMPLATE = "matched-sample/explorer.html"
OUTPUT_PATH = Path(
    "../../results/figures/interactive/matched-sample/matched_sample_explorer.html"
)
REPORT_PATH = Path("../../results/reports/build_matched_sample_explorer_report.txt")

# State outlines (same settings as build_city_sample_explorer.py)
SIMPLIFY_DEGREES = 0.03
MIN_PART_SQ_DEGREES = 0.01
COORD_DECIMALS = 2
# Distance-map guides (near area, far line, friendly borders): simplification tolerance in
# degrees, and the width in meters within which two states' outlines count as a shared border
# (the Census outlines of neighboring states share vertices, so this only absorbs rounding).
GUIDE_SIMPLIFY_DEGREES = 0.02
SHARED_BORDER_METERS = 200

# Matches further than this from their anchor are marked on the page (as in the report).
LARGE_GAP_PCT = 0.10
# How many of the largest places in the excluded states the notes tab lists.
N_EXCLUDED_LARGEST = 8
# How many of the closest places the "How it works" matching example lists per environment.
N_CANDIDATES = 5

# Columns of each sampled city on the page, in order.
CITY_COLUMNS = [
    "set_id",
    "pair_id",
    "stratum",
    "environment",
    "role",
    "geoid",
    "city_name",
    "state_abbr",
    "pop_2025",
    "diff_abs",
    "diff_pct",
    "log_ratio",
    "displaced",
    "cap_changed",
    "record_flag",
    "city_official",
    "miles_to_supportive",
    "lat",
    "lon",
]
POOL_COLUMNS = [
    "rank",
    "geoid",
    "city_name",
    "state_abbr",
    "pop_2025",
    "miles_to_supportive",
    "cum_pop",
    "slice",
    "selected",
]
BAND_COLUMNS = [
    "city_name",
    "state_abbr",
    "environment",
    "pop_2025",
    "miles_to_supportive",
    "band",
    "lat",
    "lon",
]
READ_TYPES = {
    "geoid": str,
    "cap": str,
    "crossing_geoid": str,
    "chosen_geoid": str,
    "near_geoid": str,
    "far_geoid": str,
}


def to_json_value(value):
    """
    Return a table value as a plain JSON value: None for missing, Python numbers for NumPy ones.

    Parameters
    ----------
    value : object
        A scalar from a table.

    Returns
    -------
    object
        None, bool, int, float, or str.
    """
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def table(frame, columns):
    """
    Return a frame as {"columns": [...], "rows": [[...], ...]} for the page.

    Parameters
    ----------
    frame : pandas.DataFrame
        The table.
    columns : list of str
        The columns to send, in order.

    Returns
    -------
    dict
        The compact table.
    """
    rows = [
        [to_json_value(v) for v in row]
        for row in frame[columns].itertuples(index=False)
    ]
    return {"columns": columns, "rows": rows}


def records(frame):
    """
    Return a frame as a list of dicts with plain JSON values.

    Parameters
    ----------
    frame : pandas.DataFrame
        The table.

    Returns
    -------
    list of dict
        One dict per row.
    """
    return [
        {k: to_json_value(v) for k, v in row.items()}
        for row in frame.to_dict("records")
    ]


def round_floats(frame, digits=6):
    """Return a frame with its float columns rounded, to keep the page small."""
    return frame.round({c: digits for c in frame.columns if frame[c].dtype.kind == "f"})


def add_band(places, design):
    """
    Add each place's band: "near", "middle", or "far" from the nearest supportive state.

    Parameters
    ----------
    places : pandas.DataFrame
        labeled_places.csv.
    design : dict
        sample_design.json, with near_miles and far_miles.

    Returns
    -------
    pandas.DataFrame
        `places` with band, as build_matched_city_sample.py assigns it.
    """
    miles = places["miles_to_supportive"]
    band = pd.Series("middle", index=places.index)
    band[miles < design["near_miles"]] = "near"
    band[miles > design["far_miles"]] = "far"
    return places.assign(band=band)


def read_state_boundaries():
    """
    Return the newest Census 1:500k state boundaries, indexed by state abbreviation.

    Returns
    -------
    geopandas.GeoDataFrame
        State outlines with STATEFP and geometry columns, in longitude and latitude.
    """
    states = gpd.read_parquet(
        latest_download(BOUNDARIES_DIR, "cb_2025_us_state_500k", ".parquet")
    )
    return states.set_index("STUSPS")


def line_coordinates(lines, simplify_degrees, coord_decimals):
    """
    Return lines as simplified, rounded GeoJSON MultiLineString coordinates.

    Parameters
    ----------
    lines : shapely geometry
        Lines (LineString, MultiLineString, or a collection holding them), in longitude and
        latitude degrees; points and other parts are dropped.
    simplify_degrees : float
        Tolerance passed to shapely's simplify().
    coord_decimals : int
        Decimal places each coordinate is rounded to.

    Returns
    -------
    list
        A list of lines, each a list of [longitude, latitude] pairs.
    """
    # Keep only the line parts, join touching pieces, then simplify.
    pieces = []
    for part in getattr(lines, "geoms", [lines]):
        if part.geom_type == "LineString":
            pieces.append(part)
        elif part.geom_type == "MultiLineString":
            pieces.extend(part.geoms)
    if not pieces:
        return []
    merged = line_merge(MultiLineString(pieces)).simplify(simplify_degrees)
    parts = [
        part for part in getattr(merged, "geoms", [merged]) if len(part.coords) > 1
    ]
    return [
        [[round(x, coord_decimals), round(y, coord_decimals)] for x, y in part.coords]
        for part in parts
    ]


def distance_guides(states, kff, design):
    """
    Return the distance map's guides: the near area, the far line, and the friendly borders.

    Parameters
    ----------
    states : geopandas.GeoDataFrame
        Output of read_state_boundaries().
    kff : pandas.DataFrame
        Output of toolkit.kff_policy.load_kff_environments().
    design : dict
        sample_design.json, for near_miles, far_miles, near_reference, anchor_environment, and
        must_share.

    Returns
    -------
    dict
        GeoJSON geometries: near (MultiPolygon, the part of the anchor and must_share
        environments' states within near_miles of a supportive state), far_line
        (MultiLineString, the line at far_miles in those states), and borders
        (MultiLineString, the state lines those states share with a supportive state).
    """
    projected = states.to_crs(DISTANCE_CRS)
    environment = kff["environment"].reindex(projected.index)
    reference = projected[environment == design["near_reference"]].union_all()
    banded = [design["anchor_environment"]] + design["must_share"]
    clip = projected[environment.isin(banded)].union_all()
    near = reference.buffer(design["near_miles"] * METERS_PER_MILE).intersection(clip)
    far_line = reference.buffer(
        design["far_miles"] * METERS_PER_MILE
    ).boundary.intersection(clip)
    borders = reference.boundary.intersection(clip.buffer(SHARED_BORDER_METERS))

    def to_degrees(geom):
        # Back from the distance projection to longitude and latitude for the page.
        return gpd.GeoSeries([geom], crs=DISTANCE_CRS).to_crs(4326).iloc[0]

    return {
        "near": {
            "type": "MultiPolygon",
            "coordinates": simplified_multipolygon(
                to_degrees(near),
                GUIDE_SIMPLIFY_DEGREES,
                MIN_PART_SQ_DEGREES,
                COORD_DECIMALS,
            ),
        },
        "far_line": {
            "type": "MultiLineString",
            "coordinates": line_coordinates(
                to_degrees(far_line), GUIDE_SIMPLIFY_DEGREES, COORD_DECIMALS
            ),
        },
        "borders": {
            "type": "MultiLineString",
            "coordinates": line_coordinates(
                to_degrees(borders), GUIDE_SIMPLIFY_DEGREES, COORD_DECIMALS
            ),
        },
    }


def state_outlines(states, kff, sampled_states):
    """
    Return the simplified outline of every state and DC as GeoJSON features.

    Parameters
    ----------
    states : geopandas.GeoDataFrame
        Output of read_state_boundaries().
    kff : pandas.DataFrame
        Output of toolkit.kff_policy.load_kff_environments().
    sampled_states : set of str
        Abbreviations of states with a city in any sample.

    Returns
    -------
    list of dict
        One Feature per state, sorted by abbreviation, with properties abbr, name,
        environment, kff_status, litigation (notes mention litigation), and sampled.
    """
    features = []
    for abbr in sorted(kff.index):
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "abbr": abbr,
                    "name": kff.loc[abbr, "state_name"],
                    "environment": kff.loc[abbr, "environment"],
                    "kff_status": kff.loc[abbr, "kff_status"],
                    "litigation": bool(kff.loc[abbr, "notes_mentions_litigation"]),
                    "sampled": abbr in sampled_states,
                },
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": simplified_multipolygon(
                        states.loc[abbr, "geometry"],
                        SIMPLIFY_DEGREES,
                        MIN_PART_SQ_DEGREES,
                        COORD_DECIMALS,
                    ),
                },
            }
        )
    return features


def summaries(variants, environments):
    """
    Return the match quality and state concentration of every cap's sample.

    Parameters
    ----------
    variants : pandas.DataFrame
        matched_city_sets_variants.csv.
    environments : list of str
        The environments, anchor first.

    Returns
    -------
    quality : dict
        {cap: list of match_quality() rows by environment}.
    quality_band : dict
        {cap: list of match_quality() rows by stratum and environment}.
    concentration : dict
        {cap: {"counts": [[environment, state_abbr, n_cities], ...], "summary": [...]}}.
    """
    quality, quality_band, concentration = {}, {}, {}
    for cap, sample in variants.groupby("cap", sort=False):
        quality[cap] = records(round_floats(match_quality(sample, by=["environment"])))
        quality_band[cap] = records(
            round_floats(match_quality(sample, by=["stratum", "environment"]))
        )
        counts, summary = state_concentration(sample)
        counts["order"] = counts["environment"].map(environments.index)
        counts = counts.sort_values(
            ["order", "n_cities", "state_abbr"], ascending=[True, False, True]
        )
        summary["order"] = summary["environment"].map(environments.index)
        concentration[cap] = {
            "counts": counts[["environment", "state_abbr", "n_cities"]].values.tolist(),
            "summary": records(
                round_floats(summary.sort_values("order").drop(columns="order"))
            ),
        }
    return quality, quality_band, concentration


def notes_data(places, kff, variants, design):
    """
    Return the facts the data-notes tab lists.

    Parameters
    ----------
    places : pandas.DataFrame
        labeled_places.csv.
    kff : pandas.DataFrame
        Output of toolkit.kff_policy.load_kff_environments().
    variants : pandas.DataFrame
        matched_city_sets_variants.csv.
    design : dict
        sample_design.json.

    Returns
    -------
    dict
        environments (places, places at or above min_pop, people, and states by
        environment), records (places whose FUNCSTAT is not A), excluded_largest, no_anchor
        (anchor-environment states with no anchor, their largest place, and their places with
        at least min_pop people in each band), kff (every
        state's KFF category and note), and sampled_flags (sampled cities in any cap whose
        record is a balance or CDP).
    """
    min_pop = design["min_pop"]
    by_env = (
        places.assign(big=places["pop_2025"] >= min_pop)
        .groupby("environment")
        .agg(
            states=("state_abbr", "nunique"),
            places=("geoid", "size"),
            places_min_pop=("big", "sum"),
            people=("pop_2025", "sum"),
        )
        .reindex(KFF_ENVIRONMENTS)
        .reset_index()
    )
    record_columns = [
        "geoid",
        "city_official",
        "city_name",
        "state_abbr",
        "funcstat",
        "record_flag",
        "pop_2025",
        "environment",
    ]
    excluded = places[places["environment"] == "excluded"].nlargest(
        N_EXCLUDED_LARGEST, "pop_2025"
    )
    anchor_env = design["anchor_environment"]
    anchors = variants[(variants["cap"] == "none") & (variants["role"] == "anchor")]
    no_anchor = []
    banded = add_band(places, design)
    for abbr in sorted(
        set(kff.index[kff["environment"] == anchor_env]) - set(anchors["state_abbr"])
    ):
        state = banded[(banded["state_abbr"] == abbr) & (banded["pop_2025"] >= min_pop)]
        largest = places[places["state_abbr"] == abbr].nlargest(1, "pop_2025").iloc[0]
        no_anchor.append(
            {
                "abbr": abbr,
                "city": largest["city_name"],
                "pop": int(largest["pop_2025"]),
                **{
                    f"n_{band}": int((state["band"] == band).sum())
                    for band in ["near", "middle", "far"]
                },
            }
        )
    flagged = variants[variants["record_flag"] != "ok"][
        ["cap", "set_id", "environment", "city_official", "record_flag"]
    ]
    return {
        "environments": records(by_env),
        "records": records(places[places["funcstat"] != "A"][record_columns]),
        "excluded_largest": records(excluded[["city_name", "state_abbr", "pop_2025"]]),
        "no_anchor": no_anchor,
        "kff": records(
            kff.reset_index()[
                [
                    "state_abbr",
                    "state_name",
                    "environment",
                    "kff_status",
                    "notes_text",
                    "notes_mentions_litigation",
                ]
            ]
        ),
        "sampled_flags": records(flagged),
    }


def match_candidates(places, sample, design):
    """
    Return, for every set, the places closest in population to its anchor in each environment.

    Candidates are ranked as in toolkit.matched_sampling.match_sets: by absolute population
    difference from the anchor, ties broken by GEOID. In the must_share environments only
    places in the anchor's band count. Each set lists at least N_CANDIDATES places per
    environment, and always every place down to the one chosen.

    Parameters
    ----------
    places : pandas.DataFrame
        labeled_places.csv.
    sample : pandas.DataFrame
        The uncapped sample (rows of matched_city_sets_variants.csv with cap "none").
    design : dict
        sample_design.json.

    Returns
    -------
    dict
        A compact table with set_id, environment, rank (1 = closest), city_name, state_abbr,
        pop_2025, miles (to the nearest supportive state), diff_pct (difference from the anchor
        over the anchor's population), chosen (the set's match), and taken_by (the earlier set
        that had already taken the place, or null).

    Raises
    ------
    ValueError
        If a set's match is not the closest place that no earlier set had taken, i.e. the
        listing disagrees with the sample.
    """
    anchor_rows = sample[sample["role"] == "anchor"].set_index("set_id")
    anchors = anchor_rows["pop_2025"]
    matches = sample[sample["role"] == "match"]
    places = add_band(places, design)
    rows = []
    for env in design["match_environments"]:
        pool = places[places["environment"] == env].reset_index(drop=True)
        pops = pool["pop_2025"].to_numpy(dtype=np.int64)
        geoids = pool["geoid"].to_numpy()
        bands = pool["band"].to_numpy()
        env_matches = matches[matches["environment"] == env]
        taken_by = env_matches.set_index("geoid")["set_id"].to_dict()
        chosen_of = env_matches.set_index("set_id")["geoid"].to_dict()
        for set_id, anchor_pop in anchors.items():
            gaps = np.abs(pops - int(anchor_pop))
            order = np.lexsort((geoids, gaps))
            if env in design["must_share"]:
                order = order[bands[order] == anchor_rows.at[set_id, "stratum"]]
            free = [
                k
                for k, i in enumerate(order)
                if taken_by.get(geoids[i], set_id) >= set_id
            ]
            if geoids[order[free[0]]] != chosen_of[set_id]:
                raise ValueError(
                    f"Set {set_id} ({env}): the match is not the closest untaken place"
                )
            for k, i in enumerate(order[: max(N_CANDIDATES, free[0] + 1)]):
                by = taken_by.get(geoids[i])
                rows.append(
                    {
                        "set_id": int(set_id),
                        "environment": env,
                        "rank": k + 1,
                        "city_name": pool.at[i, "city_name"],
                        "state_abbr": pool.at[i, "state_abbr"],
                        "pop_2025": int(pops[i]),
                        "miles": round(float(pool.at[i, "miles_to_supportive"]), 1),
                        "diff_pct": round((pops[i] - anchor_pop) / anchor_pop, 6),
                        "chosen": k == free[0],
                        "taken_by": int(by) if by is not None and by < set_id else None,
                    }
                )
    frame = pd.DataFrame(rows)
    return table(frame, list(frame.columns))


def build_data():
    """
    Read the inputs and return the page's data.

    Returns
    -------
    dict
        The data embedded as window.PAGE_DATA.

    Raises
    ------
    ValueError
        If the variants file does not hold every cap in sample_design.json.
    """
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    variants = pd.read_csv(
        VARIANTS_PATH, dtype=READ_TYPES, keep_default_na=False, na_values=[""]
    )
    pool = pd.read_csv(POOL_PATH, dtype=READ_TYPES)
    slices = pd.read_csv(
        SLICES_PATH, dtype=READ_TYPES, keep_default_na=False, na_values=[""]
    )
    pairs = pd.read_csv(PAIRS_PATH, dtype=READ_TYPES)
    tests = pd.read_csv(TESTS_PATH)
    places = pd.read_csv(PLACES_PATH, dtype=READ_TYPES)
    kff = load_kff_environments(KFF_PATH)
    states = read_state_boundaries()

    if list(variants["cap"].drop_duplicates()) != design["caps"]:
        raise ValueError("The variants file and sample_design.json list different caps")
    environments = [design["anchor_environment"]] + design["match_environments"]
    if sorted(environments) != sorted(SAMPLE_ENVIRONMENTS):
        raise ValueError(
            f"Unexpected environments in sample_design.json: {environments}"
        )

    quality, quality_band, concentration = summaries(variants, environments)
    # Places on the distance map: the anchor and must_share environments, at least min_pop.
    banded = add_band(places, design)
    banded = banded[
        banded["environment"].isin(
            [design["anchor_environment"]] + design["must_share"]
        )
        & (banded["pop_2025"] >= design["min_pop"])
    ]
    variants = round_floats(variants)
    slices["adjustment"] = slices["adjustment"].fillna("")
    kff_labels = (
        kff.groupby("environment")["kff_status"]
        .agg(lambda s: sorted(s.unique()))
        .to_dict()
    )
    total = int(pool["pop_2025"].sum())

    return {
        "meta": {
            "design": design,
            "environments": [
                {
                    "id": env,
                    "kff_statuses": kff_labels[env],
                    "n_states": int((kff["environment"] == env).sum()),
                }
                for env in environments + ["excluded"]
            ],
            "pool_size": len(pool),
            "pool_total": total,
            "slice_width": total / design["n_pairs"],
            "large_gap_pct": LARGE_GAP_PCT,
            "kff_file": pd.read_csv(KFF_PATH)["kff_file"].iloc[0],
            # The shared helpers (pilot-scenarios/common.js) read the chatbot list from
            # meta.providers; this page has no chatbots.
            "providers": [],
        },
        "tests": records(tests),
        "samples": {
            cap: table(sample, CITY_COLUMNS)
            for cap, sample in variants.groupby("cap", sort=False)
        },
        "quality": quality,
        "quality_band": quality_band,
        "concentration": concentration,
        "pool": table(pool, POOL_COLUMNS),
        "slices": records(round_floats(slices, 1)),
        "pairs": records(round_floats(pairs)),
        "bands": table(round_floats(banded, 4), BAND_COLUMNS),
        "states": state_outlines(states, kff, set(variants["state_abbr"])),
        "guides": distance_guides(states, kff, design),
        "notes": notes_data(places, kff, variants, design),
        "candidates": match_candidates(
            places, variants[variants["cap"] == "none"], design
        ),
    }


def write_report(data, size_mb):
    """
    Write what the page holds.

    Parameters
    ----------
    data : dict
        Output of build_data().
    size_mb : float
        Size of the written page, in megabytes.
    """
    design = data["meta"]["design"]
    lines = [
        "build_matched_sample_explorer.py report",
        "",
        f"Page: {OUTPUT_PATH.name} ({size_mb:.2f} MB)",
        f"Sets: {design['n_sets']} in {len(data['pairs'])} near/far pairs; anchor environment: "
        f"{design['anchor_environment']}",
        f"Caps: {', '.join(design['caps'])}",
        *[
            f"  cap {cap}: {len(t['rows'])} cities"
            for cap, t in data["samples"].items()
        ],
        f"Anchor pool cities: {len(data['pool']['rows'])}",
        f"Slices: {len(data['slices'])}",
        f"Distance-map places: {len(data['bands']['rows'])}",
        f"State outlines: {len(data['states'])}",
        f"Census records not FUNCSTAT A: {len(data['notes']['records'])}",
        f"KFF notes: {len(data['notes']['kff'])}",
        f"Matching-example candidates: {len(data['candidates']['rows'])}",
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build the page and its report.
    """
    data = build_data()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        render_template(TEMPLATES_DIR, TEMPLATE, data), encoding="utf-8"
    )
    size_mb = OUTPUT_PATH.stat().st_size / 1e6
    write_report(data, size_mb)
    print(f"Wrote {OUTPUT_PATH} ({size_mb:.2f} MB)")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
