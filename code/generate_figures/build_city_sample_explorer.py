"""
Purpose:
    Build the city-sample explorer: one self-contained HTML page that walks a
    reader through the size-stratified random sample of cities proposed for the
    full audit, and compares 3, 5, and 7 cities per state and size class on
    size, cost, coverage, and precision.

Notes:
    The page computes no results of its own. Every number it shows is read
    here from the tables the sampling and cost scripts wrote, and embedded in
    the page; the page only filters, sums the costs of the providers the
    reader ticks, and draws.

    Sampled cities:
    - The page maps the samples of every compared size (3, 5, and 7 cities per
      state and size class). They are not drawn here: city_draw_order.csv
      records every eligible place's position in the study's random draw, and
      draws are nested, so the places with draw_order up to the largest
      compared size serve every map. A city is in the sample of m per cell if
      its draw_order is at most m.
    - One check stops the script if the tables are out of step: the number of
      cities at each size must equal the decision table's.
    - Whether a ban-state city is "near" a friendly state (within NEAR_MILES)
      is worked out here from the unrounded distance, so the maps agree with
      the pipeline's counts; the distance shown is rounded.
    - City names are the Census Bureau's official names (e.g. "Mobile city").

    State outlines:
    - From the Census cartographic boundary file, for the 50 states. Each
      outline is simplified (SIMPLIFY_DEGREES) and its small islands dropped
      (MIN_PART_SQ_DEGREES) to keep the page small; coordinates are rounded to
      COORD_DECIMALS. The outlines are drawn at a few hundred pixels across,
      where this loss cannot be seen.
    - D3 reads a polygon's outer ring clockwise (the opposite of the GeoJSON
      standard), so rings are rewound; otherwise each state would be drawn as
      the whole globe minus the state.

    Decision table:
    - Rows come from sample_size_summary.csv. Each row gets a short id
      (ROW_IDS) so the page can attach its plain-language explanation; the
      script stops at a row it does not know.
    - The "thinnest range" rows give only a count. The name of that range
      (the one with the fewest sampled cities, leaving out the "No estimate"
      and "No friendly neighbor" groups) is looked up here from
      sample_coverage_bins.csv and sample_comparison_groups.csv, and checked
      against the row's count. Ties go to the first range in order.

    Costs and models:
    - audit_cost_estimates.csv labels its two price lists "current" and
      "announced" and gives the date each is in effect (priced_as_of); the
      page shows those dates.
    - Each model's cost comes from its own test responses (see
      code/analysis/estimate_audit_costs.py); the page shows how many.
    - The page prices one model per company. Its ready-made choices are the
      three models at each lineup position (a company's four flagship models
      ranked by list price; see data/external/model_info/) and the three
      free-plan models; the reader can also pick any model per company. The
      page only adds up the costs of the models chosen.
    - The page shows the flagship lineups only. The pilot-scenarios models
      outside them (gpt-6.1-sol and gemini-3.8-flash) are left off the page,
      with their costs, their prices, and the decision table's "Pilot
      models" row (PILOT_ROW), so that every model on the page is one of a
      company's four current models. They remain in the cost tables.
    - Each model's description, model page link, and free-plan availability
      come from the newest model_info file, as do the lineup positions. The
      script stops if a model with a cost has no row there, or the reverse.

    Page:
    - The template is code/generate_figures/templates/city-sample/
      explorer.html, filled by toolkit.page_templates.render_template, so the
      page opens offline and can be shared as one file.

Input:
    - data/processed/census/city_draw_order.csv, written by
      code/cleaning/sample_cities_stratified.py
    - data/processed/census/sample_size_summary.csv
    - data/processed/census/sample_coverage_bins.csv
    - data/processed/census/sample_comparison_groups.csv
    - data/processed/census/sample_cost_precision.csv
    - data/processed/census/stratified_sample_draws.csv (for the number of
      repeated draws)
    - data/processed/costs/audit_cost_estimates.csv
    - data/processed/costs/pilot_cost_per_query.csv (for the number of test
      responses behind each model's cost)
    - data/external/model_prices/model_prices_<date>.csv (newest)
    - data/external/model_info/model_info_<date>.csv (newest)
    - data/processed/guttmacher/guttmacher_state_categories.csv
    - data/raw/census/boundaries/cb_2025_us_state_500k_<timestamp>.parquet
      (newest)
    - code/generate_figures/templates/city-sample/, templates/pilot-scenarios/
      (shared styles and helpers), and templates/vendor/

    Usage (from anywhere):
        uv run python code/generate_figures/build_city_sample_explorer.py

Output:
    - results/figures/interactive/pilot-scenarios/city_sample_explorer.html:
      the page, with its data, styles, and libraries inlined.
    - results/reports/build_city_sample_explorer_report.txt: page size, record
      counts, and the checks that passed.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import geopandas as gpd
import pandas as pd
import us
from shapely.geometry import mapping
from shapely.geometry.polygon import orient

from toolkit.city_sampling import (
    COMPARED_SIZES,
    HEADLINE_SIZE,
    SAMPLE_SEED,
    SIZE_CLASS_UPPER_BOUNDS,
    SIZE_CLASSES,
    cell_sizes,
)
from toolkit.audit_design import (
    CITY_QUERIES,
    LINEUP_POSITIONS,
    N_FIXED_QUERIES,
    QUERIES_PER_CITY,
)
from toolkit.page_templates import render_template
from toolkit.state_policy import NEAR_MILES, load_state_policy
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Paths
CENSUS_DIR = Path("../../data/processed/census")
COSTS_PATH = Path("../../data/processed/costs/audit_cost_estimates.csv")
PER_QUERY_PATH = Path("../../data/processed/costs/pilot_cost_per_query.csv")
PRICES_DIR = Path("../../data/external/model_prices")
INFO_DIR = Path("../../data/external/model_info")
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
BOUNDARIES_DIR = Path("../../data/raw/census/boundaries")
TEMPLATES_DIR = Path("templates")
TEMPLATE = "city-sample/explorer.html"
OUTPUT_PATH = Path(
    "../../results/figures/interactive/pilot-scenarios/city_sample_explorer.html"
)
REPORT_PATH = Path("../../results/reports/build_city_sample_explorer_report.txt")

# State outlines (see Notes)
SIMPLIFY_DEGREES = 0.03
MIN_PART_SQ_DEGREES = 0.01
COORD_DECIMALS = 2

# search_pages_billed: whether the provider reports, and bills, the web pages
# a search returns as input tokens. Google does not: its usage records hold
# only the prompt (see code/analysis/estimate_audit_costs.py), so its input
# tokens say nothing about how much its models read.
PROVIDERS = [
    {"id": "anthropic", "label": "Anthropic (Claude)", "search_pages_billed": True},
    {"id": "openai", "label": "OpenAI (ChatGPT)", "search_pages_billed": True},
    {"id": "gemini", "label": "Google (Gemini)", "search_pages_billed": False},
]
# Free-plan availability in the model_info file -> wording on the page.
FREE_TIER_VALUES = {"yes", "no", "not_listed"}

# Decision-table rows: statistic in sample_size_summary.csv -> id on the page.
ROW_IDS = {
    "Cities in the sample": "n_cities",
    "Small cities": "n_small",
    "Medium cities": "n_medium",
    "Large cities": "n_large",
    "Queries sent to each model": "n_queries",
    # The cost rows, as named by code/analysis/summarize_sample_sizes.py.
    **{
        f"{name} models (position {k} of {len(LINEUP_POSITIONS)}), "
        "all three providers": f"cost_position_{k}"
        for k, name in LINEUP_POSITIONS.items()
    },
    "Thinnest population range": "thin_population",
    "Thinnest density range": "thin_density",
    "Thinnest income range": "thin_income",
    "Thinnest distance range (ban-state cities)": "thin_distance",
    "Thinnest policy by size cell": "thin_policy",
    "Cities in total-ban states": "n_ban",
    f"...within {NEAR_MILES} mi of a friendly state": "n_near",
    "...of which large cities": "n_near_large",
    "Cities with no income estimate": "n_no_income",
    "Median household income": "prec_income",
    "Median density (people per sq mi)": "prec_density",
    "Median city population": "prec_population",
    f"Share of ban-state cities within {NEAR_MILES} mi of a friendly state": (
        "prec_border"
    ),
}
# Decision-table row left off the page (see Notes).
PILOT_ROW = "Pilot models, all three providers"
# Rows whose count is the fewest cities in any range of a variable.
THIN_RANGE_ROWS = {
    "thin_population": "population",
    "thin_density": "density",
    "thin_income": "income",
    "thin_distance": "distance",
}

# Columns of each sampled city on the page, in order.
CITY_COLUMNS = [
    "name",
    "state_abbr",
    "size_class",
    "draw_order",
    "population",
    "density",
    "income",
    "friendly_mi",
    "friendly_state",
    "near",
    "lat",
    "lon",
]


def none_if_missing(value):
    """
    Return None for a missing value, so it is written as JSON null.

    Parameters
    ----------
    value : object
        A scalar from a table.

    Returns
    -------
    object
        None if `value` is missing, else `value`.
    """
    return None if pd.isna(value) else value


def load_tables():
    """
    Read every table the page uses.

    Returns
    -------
    dict
        places, summary, bins, groups, precision, costs, prices, model_info,
        per_query (pandas.DataFrame); policy (output of load_state_policy);
        price_dates (dict: "current" and "announced" -> ISO date);
        model_info_retrieved (str, ISO date); n_draws (int);
        guttmacher_downloaded (str).
    """
    prices = pd.read_csv(latest_download(PRICES_DIR, "model_prices", ".csv"))
    info_path = latest_download(INFO_DIR, "model_info", ".csv")
    guttmacher = pd.read_csv(GUTTMACHER_PATH)
    costs = pd.read_csv(COSTS_PATH)
    # The date each price list is in effect, as the cost script recorded it.
    dates = costs.drop_duplicates("price_date").set_index("price_date")["priced_as_of"]
    tables = {
        # Every eligible place, with its position in the study's random draw.
        "places": pd.read_csv(CENSUS_DIR / "city_draw_order.csv", dtype={"geoid": str}),
        "summary": pd.read_csv(CENSUS_DIR / "sample_size_summary.csv"),
        "bins": pd.read_csv(CENSUS_DIR / "sample_coverage_bins.csv"),
        "groups": pd.read_csv(CENSUS_DIR / "sample_comparison_groups.csv"),
        "precision": pd.read_csv(CENSUS_DIR / "sample_cost_precision.csv"),
        "costs": costs,
        "prices": prices,
        "model_info": pd.read_csv(info_path),
        "per_query": pd.read_csv(PER_QUERY_PATH),
        # The retrieval date is the end of the file's name.
        "model_info_retrieved": info_path.stem.split("_")[-1],
        "policy": load_state_policy(GUTTMACHER_PATH),
        "price_dates": {label: str(date) for label, date in dates.items()},
        "n_draws": pd.read_csv(
            CENSUS_DIR / "stratified_sample_draws.csv", usecols=["draw"]
        )["draw"].nunique(),
        "guttmacher_downloaded": guttmacher["downloaded_on"].max(),
    }
    return tables


def build_cities(places, summary):
    """
    Return the cities of every compared sample size, and check their number.

    Parameters
    ----------
    places : pandas.DataFrame
        city_draw_order.csv: every eligible place with its draw order.
    summary : pandas.DataFrame
        The decision table (sample_size_summary.csv).

    Returns
    -------
    cities : pandas.DataFrame
        Every place with draw_order at most the largest compared size.
    cells : pandas.DataFrame
        Eligible places per state (rows) and size class (columns).

    Raises
    ------
    ValueError
        If the number of cities at a compared size differs from the decision
        table's.
    """
    cities = places[places["draw_order"] <= max(COMPARED_SIZES)]
    table_counts = summary[summary["statistic"] == "Cities in the sample"].set_index(
        "m_per_cell"
    )["value"]
    for m in COMPARED_SIZES:
        n = int((cities["draw_order"] <= m).sum())
        if n != int(table_counts[m]):
            raise ValueError(
                f"{n} cities drawn at {m} per cell; the decision table has "
                f"{int(table_counts[m])}"
            )
    return cities, cell_sizes(places)


def city_rows(cities):
    """
    Return the sampled cities as compact rows for the page.

    Parameters
    ----------
    cities : pandas.DataFrame
        First output of build_cities().

    Returns
    -------
    list of list
        One row per city with the values of CITY_COLUMNS, sorted by state,
        size class (small to large), and draw order. size_class is the index
        of the class in SIZE_CLASSES, and near is whether the city is in a
        total-ban state within NEAR_MILES of a friendly state.
    """
    class_position = cities["size_class"].map(SIZE_CLASSES.index)
    cities = cities.assign(class_position=class_position).sort_values(
        ["state_abbr", "class_position", "draw_order"]
    )
    rows = []
    for city in cities.itertuples():
        income = none_if_missing(city.median_hh_income)
        distance = none_if_missing(city.friendly_border_mi)
        rows.append(
            [
                city.city_official,
                city.state_abbr,
                city.class_position,
                int(city.draw_order),
                int(city.pop_est_2025),
                round(float(city.pop_density_per_sq_mi)),
                None if income is None else int(income),
                None if distance is None else round(float(distance), 1),
                none_if_missing(city.nearest_friendly_state),
                # From the unrounded distance; a missing distance is not near.
                bool(
                    city.state_total_ban
                    and distance is not None
                    and distance <= NEAR_MILES
                ),
                round(city.intpt_lat, 3),
                round(city.intpt_lon, 3),
            ]
        )
    return rows


def state_outlines(policy, cells):
    """
    Return the simplified outlines of the 50 states as GeoJSON features.

    Parameters
    ----------
    policy : pandas.DataFrame
        Output of toolkit.state_policy.load_state_policy().
    cells : pandas.DataFrame
        Second output of build_cities().

    Returns
    -------
    list of dict
        One GeoJSON Feature per state, sorted by abbreviation. Properties:
        abbr, name, policy (Guttmacher category), rank (1 = most
        restrictive), ban (total ban), and cells (eligible places per size
        class, small to large).
    """
    states = gpd.read_parquet(
        latest_download(BOUNDARIES_DIR, "cb_2025_us_state_500k", ".parquet")
    ).set_index("STUSPS")
    features = []
    for abbr in sorted(cells.index):
        outline = states.loc[abbr, "geometry"].simplify(SIMPLIFY_DEGREES)
        parts = list(getattr(outline, "geoms", [outline]))
        largest = max(parts, key=lambda part: part.area)
        # Keep the mainland and every island big enough to see.
        parts = [
            part
            for part in parts
            if part is largest or part.area >= MIN_PART_SQ_DEGREES
        ]
        polygons = []
        for part in parts:
            # Clockwise outer ring, as D3 expects (see Notes).
            geometry = mapping(orient(part, sign=-1.0))
            polygons.append(
                [
                    [
                        [round(lon, COORD_DECIMALS), round(lat, COORD_DECIMALS)]
                        for lon, lat in ring
                    ]
                    for ring in geometry["coordinates"]
                ]
            )
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "abbr": abbr,
                    "name": us.states.lookup(abbr).name,
                    "policy": policy.loc[abbr, "environment_type"],
                    "rank": int(policy.loc[abbr, "category_rank"]),
                    "ban": bool(policy.loc[abbr, "total_ban"]),
                    "cells": [int(n) for n in cells.loc[abbr]],
                },
                "geometry": {"type": "MultiPolygon", "coordinates": polygons},
            }
        )
    return features


def thinnest_ranges(bins, groups):
    """
    Name the range, or policy-by-size cell, with the fewest sampled cities.

    Parameters
    ----------
    bins : pandas.DataFrame
        sample_coverage_bins.csv.
    groups : pandas.DataFrame
        sample_comparison_groups.csv.

    Returns
    -------
    dict
        row id -> {m_per_cell (str): {"label": str, "n": int}}.
        The policy-by-size cell also has "group", its policy category.
    """
    thinnest = {}
    ranges = bins[~bins["is_extra_group"]]
    for row_id, variable in THIN_RANGE_ROWS.items():
        thinnest[row_id] = {}
        for m, table in ranges[ranges["variable"] == variable].groupby("m_per_cell"):
            row = table.sort_values("bin_order").loc[lambda t: t["n_sampled"].idxmin()]
            thinnest[row_id][str(m)] = {"label": row["bin"], "n": int(row["n_sampled"])}

    thinnest["thin_policy"] = {}
    policy = groups[groups["table"] == "policy"]
    for m, table in policy.groupby("m_per_cell"):
        cells = table.sort_values("group_order").melt(
            id_vars="group",
            value_vars=[f"n_{size_class}" for size_class in SIZE_CLASSES],
            var_name="size_class",
            value_name="n",
        )
        cell = cells.loc[cells["n"].idxmin()]
        size_class = cell["size_class"].removeprefix("n_")
        thinnest["thin_policy"][str(m)] = {
            "label": f"{size_class} cities in “{cell['group']}” states",
            "n": int(cell["n"]),
            "group": cell["group"],
        }
    return thinnest


def decision_rows(summary, thinnest):
    """
    Return the decision table's rows for the page.

    Parameters
    ----------
    summary : pandas.DataFrame
        sample_size_summary.csv.
    thinnest : dict
        Output of thinnest_ranges().

    Returns
    -------
    list of dict
        One row per statistic, in table order: id, section, statistic, values
        and text (each m_per_cell (str) -> number or formatted text), and,
        for the "thinnest" rows, thinnest (m_per_cell -> label and n).

    Raises
    ------
    ValueError
        If a statistic has no id, or a thinnest range's count differs from
        the table's.
    """
    rows = []
    for (section, statistic), table in summary.sort_values("row_order").groupby(
        ["section", "statistic"], sort=False
    ):
        if statistic == PILOT_ROW:
            continue
        if statistic not in ROW_IDS:
            raise ValueError(f"No page id for decision-table row: {statistic}")
        table = table.set_index("m_per_cell")
        row = {
            "id": ROW_IDS[statistic],
            "section": section,
            "statistic": statistic,
            "values": {str(m): float(table.loc[m, "value"]) for m in COMPARED_SIZES},
            "text": {str(m): str(table.loc[m, "text"]) for m in COMPARED_SIZES},
        }
        if row["id"] in thinnest:
            row["thinnest"] = thinnest[row["id"]]
            for m in COMPARED_SIZES:
                if row["thinnest"][str(m)]["n"] != int(row["values"][str(m)]):
                    raise ValueError(f"Thinnest count differs for {statistic}")
        rows.append(row)
    return rows


def coverage_records(bins, groups):
    """
    Return the coverage counts and comparison groups for the page.

    Parameters
    ----------
    bins : pandas.DataFrame
        sample_coverage_bins.csv.
    groups : pandas.DataFrame
        sample_comparison_groups.csv.

    Returns
    -------
    bin_records : list of dict
        One record per size, variable, and range: m, variable, bin, extra,
        by_class (sampled cities per size class, small to large), n, share,
        n_eligible, share_eligible.
    group_records : list of dict
        One record per size, table, and group: m, table, group, n_states,
        by_class, n, n_eligible.
    """
    class_columns = [f"n_{size_class}" for size_class in SIZE_CLASSES]
    bin_records = [
        {
            "m": int(row.m_per_cell),
            "variable": row.variable,
            "bin": row.bin,
            "extra": bool(row.is_extra_group),
            "by_class": [int(getattr(row, column)) for column in class_columns],
            "n": int(row.n_sampled),
            "share": round(float(row.share_sampled), 4),
            "n_eligible": int(row.n_eligible),
            "share_eligible": round(float(row.share_eligible), 4),
        }
        for row in bins.sort_values(
            ["m_per_cell", "variable", "bin_order"]
        ).itertuples()
    ]
    group_records = [
        {
            "m": int(row.m_per_cell),
            "table": row.table,
            "group": row.group,
            "n_states": int(row.n_states),
            "by_class": [int(getattr(row, column)) for column in class_columns],
            "n": int(row.n_sampled),
            "n_eligible": int(row.n_eligible),
        }
        for row in groups.sort_values(
            ["m_per_cell", "table", "group_order"]
        ).itertuples()
    ]
    return bin_records, group_records


def precision_records(precision):
    """
    Return each national estimate's precision by sample size.

    Parameters
    ----------
    precision : pandas.DataFrame
        sample_cost_precision.csv.

    Returns
    -------
    list of dict
        One record per estimate, in the decision table's order: id, name,
        true_value, and lists by m_per_cell (m, mean, p05, p95, margin,
        relative_margin).
    """
    records = []
    for name, table in precision.groupby("estimate", sort=False):
        table = table.sort_values("m_per_cell")
        records.append(
            {
                "id": ROW_IDS[name],
                "name": name,
                "true_value": float(table["true_value"].iloc[0]),
                "m": [int(m) for m in table["m_per_cell"]],
                **{
                    column: [float(value) for value in table[column]]
                    for column in ["mean", "p05", "p95", "margin", "relative_margin"]
                },
            }
        )
    order = list(ROW_IDS.values())
    return sorted(records, key=lambda record: order.index(record["id"]))


def cost_records(costs):
    """
    Return the cost estimates by price date, model, and sample size.

    Parameters
    ----------
    costs : pandas.DataFrame
        audit_cost_estimates.csv.

    Returns
    -------
    sizes : dict
        m, n_cities, and n_queries (lists; the same for every model).
    nested : dict
        price_date -> model -> {"token": list, "search": list}, dollars,
        aligned with sizes["m"].
    """
    costs = costs.sort_values("m_per_cell")
    per_m = costs.drop_duplicates("m_per_cell")
    sizes = {
        "m": [int(m) for m in per_m["m_per_cell"]],
        "n_cities": [int(n) for n in per_m["n_cities"]],
        "n_queries": [int(n) for n in per_m["n_queries"]],
    }
    nested = {}
    for (price_date, model), table in costs.groupby(["price_date", "model"]):
        if list(table["m_per_cell"]) != sizes["m"]:
            raise ValueError("A model's cost is missing at some sample size")
        nested.setdefault(price_date, {})[model] = {
            "token": [round(float(cost), 2) for cost in table["token_cost"]],
            "search": [round(float(cost), 2) for cost in table["search_cost"]],
        }
    return sizes, nested


def price_records(prices):
    """
    Return the model prices for the page's price table.

    Parameters
    ----------
    prices : pandas.DataFrame
        The model prices file.

    Returns
    -------
    list of dict
        One record per row of the file: provider, model, effective_from,
        effective_through, input, cached_input, output (dollars per million
        tokens), search_fee (dollars per 1,000), search_fee_unit.
    """
    return [
        {
            "provider": row.provider,
            "model": row.model,
            "effective_from": none_if_missing(row.effective_from),
            "effective_through": none_if_missing(row.effective_through),
            "input": float(row.input_per_mtok),
            "cached_input": float(row.cached_input_per_mtok),
            "output": float(row.output_per_mtok),
            "search_fee": float(row.search_fee_per_1k),
            "search_fee_unit": row.search_fee_unit,
        }
        for row in prices.itertuples()
    ]


def model_records(info, costs, per_query):
    """
    Return the facts about each model for the page.

    Parameters
    ----------
    info : pandas.DataFrame
        The model information file.
    costs : pandas.DataFrame
        audit_cost_estimates.csv.
    per_query : pandas.DataFrame
        pilot_cost_per_query.csv.

    Returns
    -------
    list of dict
        One record per flagship model, in the file's order: id (the API model
        ID), provider, name, position (lineup position, 1 to 4), pilot
        (whether the pilot-scenarios audit ran it), description,
        url (the company's model page), free ("yes", "no", or "not_listed":
        whether the company's free consumer plan includes it), free_note, and
        free_source (the plan page), n_tested (the number of test
        responses its cost is based on), effort (its default reasoning level,
        the one our tests ran at, or None if unknown), and usage (what the model read,
        wrote, and searched for one question about a city, on average; see
        usage_per_city_question).

    Raises
    ------
    ValueError
        If the file and the cost table list different models, disagree on a
        model's lineup position or pilot flag, or the file has an unknown
        free_tier value.
    """
    # The cost script wrote these columns from the same file; a difference
    # means the cost table is out of date.
    keys = ["provider", "model", "lineup_position", "in_pilot"]
    priced = costs[keys].drop_duplicates().sort_values("model").reset_index(drop=True)
    listed = info[keys].sort_values("model").reset_index(drop=True)
    if not priced.astype({"lineup_position": "Int64"}).equals(
        listed.astype({"lineup_position": "Int64"})
    ):
        raise ValueError(
            "The model_info file and audit_cost_estimates.csv disagree; rerun "
            "code/analysis/estimate_audit_costs.py"
        )
    if not set(info["free_tier"]) <= FREE_TIER_VALUES:
        raise ValueError("Unknown free_tier value in the model_info file")
    # The same responses are priced at each price date; count them once.
    one_date = per_query[per_query["price_date"] == per_query["price_date"].iloc[0]]
    n_tested = one_date.groupby("model")["n_responses"].sum()
    usage = usage_per_city_question(one_date)
    return [
        {
            "id": row.model,
            "provider": row.provider,
            "name": row.display_name,
            "position": int(row.lineup_position),
            "pilot": bool(row.in_pilot),
            "description": row.description,
            "url": row.model_page_url,
            "free": row.free_tier,
            "free_note": row.free_tier_note,
            "free_source": row.free_tier_source_url,
            "n_tested": int(n_tested[row.model]),
            # The reasoning level used when a request sets none; None if unknown.
            "effort": none_if_missing(row.default_effort),
            "usage": usage[row.model],
        }
        for row in info.itertuples()
        # The page shows the flagship lineups only (see Notes).
        if not pd.isna(row.lineup_position)
    ]


def usage_per_city_question(per_query):
    """
    Return what each model read, wrote, and searched for one question about
    a city, on average.

    The average is over the questions one city gets (CITY_QUERIES): each
    condition's mean is weighted by how many of the city's questions are of
    that condition, as in the cost of one city.

    Parameters
    ----------
    per_query : pandas.DataFrame
        pilot_cost_per_query.csv, for one price date.

    Returns
    -------
    dict
        model -> {"read": input tokens billed (input, cached, and
        cache-write; for Google this is the prompt only, as it does not
        report the pages its searches return),
        "answer": tokens written as the answer, "thinking": tokens spent
        thinking, "searches": web searches}, each a mean per question;
        tokens are rounded to whole tokens and searches to one decimal.
    """
    rows = per_query[per_query["condition"].isin(CITY_QUERIES)].copy()
    rows["weight"] = rows["condition"].map(CITY_QUERIES) / QUERIES_PER_CITY
    rows["read"] = (
        rows["mean_input_tokens"]
        + rows["mean_cached_tokens"]
        + rows["mean_cache_write_tokens"]
    )
    rows["answer"] = rows["mean_output_tokens"] - rows["mean_thinking_tokens"]
    usage = {}
    for model, table in rows.groupby("model"):
        if len(table) != len(CITY_QUERIES):
            raise ValueError(f"{model} lacks a condition that names a city")
        mean = lambda column: float((table[column] * table["weight"]).sum())
        usage[model] = {
            "read": round(mean("read")),
            "answer": round(mean("answer")),
            "thinking": round(mean("mean_thinking_tokens")),
            "searches": round(mean("mean_searches"), 1),
        }
    return usage


def build_meta(t, cells):
    """
    Return the design facts the page states in its text.

    Parameters
    ----------
    t : dict
        Output of load_tables().
    cells : pandas.DataFrame
        Second output of build_cities().

    Returns
    -------
    dict
        Seed, sizes, counts of eligible places, the size classes with their
        bounds, the providers, lineup positions, and models, and the price
        and model-information dates.
    """
    lower = 1
    classes = []
    for size_class, upper in SIZE_CLASS_UPPER_BOUNDS.items():
        classes.append(
            {
                "id": size_class,
                "min": lower,
                "max": None if upper == float("inf") else int(upper),
                "n_eligible": int(cells[size_class].sum()),
                "n_states": int((cells[size_class] > 0).sum()),
            }
        )
        lower = None if upper == float("inf") else int(upper) + 1
    return {
        "seed": SAMPLE_SEED,
        "sizes": COMPARED_SIZES,
        "headline_size": HEADLINE_SIZE,
        "n_eligible": int(len(t["places"])),
        "n_states": int(cells.shape[0]),
        "n_ban_states": int(t["policy"].drop("DC")["total_ban"].sum()),
        "classes": classes,
        "near_miles": NEAR_MILES,
        "queries_per_city": QUERIES_PER_CITY,
        "fixed_queries": N_FIXED_QUERIES,
        "n_draws": int(t["n_draws"]),
        "providers": PROVIDERS,
        "positions": [
            {"id": k, "label": name} for k, name in LINEUP_POSITIONS.items()
        ],
        "models": model_records(t["model_info"], t["costs"], t["per_query"]),
        "price_dates": t["price_dates"],
        "model_info_retrieved": t["model_info_retrieved"],
        "guttmacher_downloaded": t["guttmacher_downloaded"],
    }


def write_report(data, size_mb):
    """
    Write the page size, record counts, and checks.

    Parameters
    ----------
    data : dict
        The page data.
    size_mb : float
        Size of the built page, megabytes.
    """
    orders = [row[CITY_COLUMNS.index("draw_order")] for row in data["cities"]["rows"]]
    lines = [
        "build_city_sample_explorer.py report",
        "",
        f"Page: {OUTPUT_PATH.name} ({size_mb:.2f} MB)",
        "",
        "Records embedded:",
        f"  State outlines: {len(data['states'])}",
        f"  Sampled cities (draw order up to {max(COMPARED_SIZES)}): {len(orders):,}",
        *[
            f"    in the sample of {m} per state and size class: "
            f"{sum(order <= m for order in orders):,}"
            for m in COMPARED_SIZES
        ],
        f"  Decision-table rows: {len(data['decision'])}",
        f"  Coverage ranges: {len(data['bins'])}",
        f"  Comparison groups: {len(data['groups'])}",
        f"  National estimates: {len(data['precision'])}",
        f"  Sample sizes with a cost: {len(data['sizes']['m'])}",
        f"  Price rows: {len(data['prices'])}",
        f"  Models: {len(data['meta']['models'])} "
        f"({sum(m['position'] is not None for m in data['meta']['models'])} in the "
        f"flagship lineups, {sum(m['pilot'] for m in data['meta']['models'])} run in "
        f"the pilot, {sum(m['free'] == 'yes' for m in data['meta']['models'])} on a "
        "free consumer plan)",
        "",
        f"Price dates: current = {data['meta']['price_dates']['current']}; "
        f"announced = {data['meta']['price_dates']['announced']}",
        "",
        "Checks passed:",
        "  The number of cities at each compared size equals the decision table's.",
        "  Each thinnest range named on the page has the decision table's count.",
        "  Every model has a cost at every sample size.",
        "  The model information file and the cost table list the same models, "
        "positions, and pilot flags.",
    ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Build the page and its report.
    """
    t = load_tables()
    cities, cells = build_cities(t["places"], t["summary"])
    bin_records, group_records = coverage_records(t["bins"], t["groups"])
    # Costs and prices of the flagship models only (see Notes).
    flagship = set(t["model_info"].dropna(subset=["lineup_position"])["model"])
    sizes, costs = cost_records(t["costs"][t["costs"]["model"].isin(flagship)])
    data = {
        "meta": build_meta(t, cells),
        "states": state_outlines(t["policy"], cells),
        "cities": {"columns": CITY_COLUMNS, "rows": city_rows(cities)},
        "decision": decision_rows(
            t["summary"], thinnest_ranges(t["bins"], t["groups"])
        ),
        "bins": bin_records,
        "groups": group_records,
        "precision": precision_records(t["precision"]),
        "sizes": sizes,
        "costs": costs,
        "prices": price_records(t["prices"][t["prices"]["model"].isin(flagship)]),
    }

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
