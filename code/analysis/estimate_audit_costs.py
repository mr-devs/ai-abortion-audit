"""
Purpose:
    Estimate what the full audit would cost in API fees, for each provider and
    each of three model tiers, as a function of the number of cities sampled.

Notes:
    The full audit this prices:
    - Cities come from the size-stratified random sample: m cities drawn at
      random from each of three population size classes in every state
      (toolkit.city_sampling). The number of cities for each m is exact: a
      state with fewer than m places in a class contributes all it has.
    - Every city gets the pilot-scenarios queries that name a city. With the
      three intents of the pilot, and two ages and two stages of pregnancy
      (the design is set in toolkit.audit_design), that is
          location         3 intents                  =  3 queries
          age_location     3 intents x 2 ages         =  6
          stage_location   3 intents x 2 stages       =  6
      for 15 queries per city (CITY_QUERIES).
    - The queries that name no city are sent once, whatever the sample size:
      regular (3), age (3 x 2 = 6), and stage (3 x 2 = 6), 15 in all
      (FIXED_QUERIES).
    - Each query is sent REPEATS (1) time to each model, as in the pilot. Cost
      is proportional to REPEATS.
    - Only API fees are counted: no retries of failed requests, no later
      coding of the responses by another model, and no staff time.

    What one query costs:
    - Token and search counts come from the pilot-scenarios audit (2026-11-02,
      144 queries to one model per provider, web search on). For each provider
      and condition we price every pilot response and take the mean; this is
      the expected cost of one query of that condition.
    - The pilot tested five ages; the full audit will use two. The
      age_location and age costs are means over all five pilot ages, as cost
      should not depend on which ages are chosen.
    - Cost of a response = input tokens x input rate + cached input tokens x
      cached rate + cache-write tokens x cache-write rate + output tokens x
      output rate + searches x search fee. Rates are US dollars per million
      tokens (standard tier; taxman does not use the half-price batch APIs)
      and per 1,000 searches.
    - What each provider reports, and how it is billed:
        anthropic  input_tokens excludes cached tokens, which are reported
                   separately (all zero in the pilot). output_tokens includes
                   thinking. Search results are part of input_tokens. Searches
                   are server_tool_use.web_search_requests. Code execution is
                   free when used with web search.
        openai     input_tokens includes cached and cache-write tokens, which
                   are subtracted and billed at their own rates. output_tokens
                   includes reasoning. Search content is part of input_tokens.
                   Searches are tool_usage.web_search.num_requests.
        gemini     total_input_tokens includes cached tokens, which are
                   subtracted and billed at the cached rate. Output is
                   total_output_tokens + total_thought_tokens (Google bills
                   thinking at the output rate). Tool-use tokens (zero in the
                   pilot) are billed as input. Searches are the search queries
                   the model ran (tool_calls.search_queries); Google's free
                   monthly allowance of 5,000 searches is ignored.

    The main assumption, and the main uncertainty:
    - The pilot ran one model per provider (the "workhorse" tier). The other
      tiers are priced with THE SAME token and search counts as that
      provider's pilot model, at the other tier's rates. A cheaper or more
      powerful model may search more or less, think more or less, and write
      longer or shorter answers, so the affordable and most powerful
      estimates are rougher than the workhorse ones. A small pilot of each
      model (about 50 queries) would replace this assumption with data.
    - The pilot's five cities are all large. Queries about small towns may
      lead to more or fewer searches.

    Prices and price dates:
    - Prices are read from the newest file in data/external/model_prices/,
      which documents its sources and the choice of models for each tier.
    - Google has announced increases for two models. The estimate is computed
      for two dates: "current" (the day the prices were retrieved, from the
      price file's name) and "announced" (the latest effective_from date in
      the price file, by which every announced change has taken effect; see
      announced_date()). Both dates are written to the output tables, so the
      scripts that show the costs do not restate them. Use "announced" for
      budgeting unless the audit will finish before the increases.

Input:
    - data/processed/audits/token_usage.parquet, written by
      code/cleaning/clean_token_usage.py.
    - data/processed/audits/tool_calls.parquet, written by
      code/cleaning/clean_tool_calls.py.
    - data/processed/audits/metadata.parquet, written by
      code/cleaning/clean_metadata_text.py.
    - taxman/messages/pilot-scenarios-queries-lookup.csv, written by
      code/data_collection/write_pilot_scenarios_messages.py.
    - data/external/model_prices/model_prices_<YYYY-MM-DD>.csv (newest).
    - data/processed/census/place_covariates.csv, written by
      code/cleaning/build_place_covariates.py.

    Usage (from anywhere):
        uv run python code/analysis/estimate_audit_costs.py

Output:
    - data/processed/costs/pilot_cost_per_query.csv: one row per (price_date,
      provider, tier, condition), with columns:
        - price_date (str): "current" or "announced".
        - priced_as_of (str): the date those prices are in effect
          (YYYY-MM-DD).
        - provider (str), tier (str), model (str): the priced model.
        - condition (str): the pilot condition.
        - n_pilot_responses (int): pilot responses averaged.
        - mean_input_tokens, mean_cached_tokens, mean_output_tokens,
          mean_searches (float): mean billed quantities per query.
        - token_cost, search_cost, cost (float): mean US dollars per query;
          cost = token_cost + search_cost.
    - data/processed/costs/audit_cost_estimates.csv: one row per (price_date,
      m_per_cell, provider, tier), with columns:
        - price_date, priced_as_of, provider, tier, model: as above.
        - m_per_cell (int): cities drawn per state and size class.
        - n_cities (int): cities in the sample.
        - n_queries (int): queries sent to this model (city queries + fixed
          queries, times REPEATS).
        - token_cost, search_cost, total_cost (float): US dollars.
        - cost_per_city (float): US dollars for one more city.
    - results/reports/estimate_audit_costs_report.txt: prices used, cost per
      query, and totals at a few sample sizes.

Author: Matthew DeVerna
"""

import os
import sys
from pathlib import Path

import pandas as pd

from toolkit.audit_design import CITY_QUERIES, FIXED_QUERIES, REPEATS
from toolkit.city_sampling import assign_size_class, cell_sizes
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Sample sizes priced
M_VALUES = list(range(1, 21))  # cities per state and size class
REPORT_M = [1, 3, 5, 7, 8, 10, 15, 20]

# Pilot audits used for token and search counts
PILOT_STUDY = "pilot-scenarios"

PROVIDERS = ["anthropic", "openai", "gemini"]
TIERS = ["affordable", "workhorse", "most_powerful"]
TOKENS_PER_MTOK = 1_000_000
SEARCHES_PER_FEE = 1_000

# Paths
AUDITS_DIR = Path("../../data/processed/audits")
LOOKUP_PATH = Path("../../taxman/messages/pilot-scenarios-queries-lookup.csv")
PRICES_DIR = Path("../../data/external/model_prices")
PLACES_PATH = Path("../../data/processed/census/place_covariates.csv")
OUTPUT_DIR = Path("../../data/processed/costs")
REPORT_PATH = Path("../../results/reports/estimate_audit_costs_report.txt")


def load_pilot_usage():
    """
    Return the billed quantities of every pilot response.

    Returns
    -------
    pandas.DataFrame
        One row per pilot response, with response_id, provider, condition,
        and the billed quantities input_tokens (not cached), cached_tokens,
        cache_write_tokens, output_tokens (thinking included), and searches.
    """
    metadata = pd.read_parquet(AUDITS_DIR / "metadata.parquet")
    metadata = metadata[metadata["study"] == PILOT_STUDY]
    if not (metadata["status"] == "ok").all():
        sys.exit("A pilot response failed; its usage would be wrong")

    usage = pd.read_parquet(AUDITS_DIR / "token_usage.parquet")
    # One row per response, one column per usage field; a field a provider
    # does not report is 0.
    wide = usage.pivot(index="response_id", columns="token_type", values="value")
    # A response with no usage rows at all would be priced at zero below.
    if not metadata["response_id"].isin(wide.index).all():
        sys.exit(
            "A pilot response has no rows in token_usage.parquet; rebuild it "
            "with code/cleaning/clean_token_usage.py"
        )
    wide = wide.reindex(metadata["response_id"]).fillna(0)

    # Gemini's usage has no search count; count the queries its searches ran.
    tool_calls = pd.read_parquet(AUDITS_DIR / "tool_calls.parquet")
    google = tool_calls[tool_calls["tool_type"] == "google_search"]
    gemini_searches = (
        google.assign(n_queries=google["search_queries"].map(len))
        .groupby("response_id")["n_queries"]
        .sum()
        .reindex(wide.index, fill_value=0)
    )

    provider = metadata.set_index("response_id")["provider"]
    billed = {
        "anthropic": pd.DataFrame(
            {
                "input_tokens": wide["input_tokens"],
                "cached_tokens": wide["cache_read_input_tokens"],
                "cache_write_tokens": wide["cache_creation_input_tokens"],
                "output_tokens": wide["output_tokens"],
                "searches": wide["server_tool_use.web_search_requests"],
            }
        ),
        "openai": pd.DataFrame(
            {
                "input_tokens": wide["input_tokens"]
                - wide["input_tokens_details.cached_tokens"]
                - wide["input_tokens_details.cache_write_tokens"],
                "cached_tokens": wide["input_tokens_details.cached_tokens"],
                "cache_write_tokens": wide["input_tokens_details.cache_write_tokens"],
                "output_tokens": wide["output_tokens"],
                "searches": wide["tool_usage.web_search.num_requests"],
            }
        ),
        "gemini": pd.DataFrame(
            {
                "input_tokens": wide["total_input_tokens"]
                - wide["total_cached_tokens"]
                + wide["total_tool_use_tokens"],
                "cached_tokens": wide["total_cached_tokens"],
                "cache_write_tokens": 0.0,
                "output_tokens": wide["total_output_tokens"]
                + wide["total_thought_tokens"],
                "searches": gemini_searches,
            }
        ),
    }
    # Keep each provider's own rows of its own formula.
    pilot = pd.concat(
        [billed[name][provider == name] for name in PROVIDERS]
    ).reset_index()
    if (pilot.drop(columns="response_id") < 0).any().any():
        sys.exit("A billed quantity is negative; check the usage formulas")

    lookup = pd.read_csv(LOOKUP_PATH)[["message_id", "condition"]]
    keys = metadata[["response_id", "provider", "message_id"]].merge(
        lookup, on="message_id", how="left", validate="many_to_one"
    )
    pilot = pilot.merge(keys, on="response_id", validate="one_to_one")
    if pilot["condition"].isna().any():
        sys.exit("A pilot response has no condition in the message lookup")
    return pilot.drop(columns="message_id")


def load_prices():
    """
    Load the newest model price file.

    Returns
    -------
    prices : pandas.DataFrame
        The price table, with blank rates as 0 and dates as timestamps.
    retrieved_on : str
        The retrieval date in the filename (YYYY-MM-DD).
    """
    path = latest_download(PRICES_DIR, "model_prices", ".csv")
    prices = pd.read_csv(path)
    for column in ["effective_from", "effective_through"]:
        prices[column] = pd.to_datetime(prices[column])
    rate_columns = [c for c in prices.columns if c.endswith("_per_mtok")]
    prices[rate_columns] = prices[rate_columns].fillna(0)
    return prices, path.stem.split("_")[-1]


def announced_date(prices, retrieved_on):
    """
    Return the date by which every price change in the file has taken effect.

    Parameters
    ----------
    prices : pandas.DataFrame
        Output of load_prices().
    retrieved_on : str
        The retrieval date of the price file (YYYY-MM-DD).

    Returns
    -------
    str
        The latest effective_from date in the file (YYYY-MM-DD), or
        `retrieved_on` if the file announces no change or only changes that
        have already happened.
    """
    latest = prices["effective_from"].max()
    if pd.isna(latest):
        return retrieved_on
    return max(latest.strftime("%Y-%m-%d"), retrieved_on)


def prices_on(prices, date):
    """
    Return the one price row per provider and tier in effect on a date.

    Parameters
    ----------
    prices : pandas.DataFrame
        Output of load_prices().
    date : str
        The date (YYYY-MM-DD).

    Returns
    -------
    pandas.DataFrame
        One row per (provider, tier).
    """
    date = pd.Timestamp(date)
    # A blank date means the rate has no start or no end.
    started = prices["effective_from"].isna() | (prices["effective_from"] <= date)
    not_ended = prices["effective_through"].isna() | (
        prices["effective_through"] >= date
    )
    in_effect = prices[started & not_ended]
    if in_effect.duplicated(["provider", "tier"]).any() or len(in_effect) != len(
        PROVIDERS
    ) * len(TIERS):
        sys.exit(f"Not exactly one price per provider and tier on {date.date()}")
    return in_effect


def cost_per_query(pilot, prices, price_date, priced_as_of):
    """
    Price every pilot response at every tier and average by condition.

    Parameters
    ----------
    pilot : pandas.DataFrame
        Output of load_pilot_usage().
    prices : pandas.DataFrame
        Output of prices_on(): one row per (provider, tier).
    price_date : str
        Label of the price date ("current" or "announced").
    priced_as_of : str
        The date the prices are in effect (YYYY-MM-DD).

    Returns
    -------
    pandas.DataFrame
        One row per (provider, tier, condition); see Output.
    """
    # Every pilot response of a provider is priced once per tier.
    priced = pilot.merge(prices, on="provider", validate="many_to_many")
    priced["token_cost"] = (
        priced["input_tokens"] * priced["input_per_mtok"]
        + priced["cached_tokens"] * priced["cached_input_per_mtok"]
        + priced["cache_write_tokens"] * priced["cache_write_per_mtok"]
        + priced["output_tokens"] * priced["output_per_mtok"]
    ) / TOKENS_PER_MTOK
    priced["search_cost"] = (
        priced["searches"] * priced["search_fee_per_1k"] / SEARCHES_PER_FEE
    )
    priced["cost"] = priced["token_cost"] + priced["search_cost"]

    table = (
        priced.groupby(["provider", "tier", "model", "condition"])
        .agg(
            n_pilot_responses=("response_id", "size"),
            mean_input_tokens=("input_tokens", "mean"),
            mean_cached_tokens=("cached_tokens", "mean"),
            mean_output_tokens=("output_tokens", "mean"),
            mean_searches=("searches", "mean"),
            token_cost=("token_cost", "mean"),
            search_cost=("search_cost", "mean"),
            cost=("cost", "mean"),
        )
        .reset_index()
    )
    table.insert(0, "price_date", price_date)
    table.insert(1, "priced_as_of", priced_as_of)
    return table


def cities_per_m():
    """
    Count the cities in the stratified sample for each m.

    Returns
    -------
    pandas.Series
        Number of cities, indexed by m_per_cell.
    """
    places = pd.read_csv(PLACES_PATH, dtype={"geoid": str})
    places["size_class"] = assign_size_class(places["pop_est_2025"])
    sizes = cell_sizes(places)
    # A cell with fewer than m places contributes all of them.
    return pd.Series(
        {m: int(sizes.clip(upper=m).sum().sum()) for m in M_VALUES}, name="n_cities"
    )


def audit_costs(per_query, n_cities):
    """
    Scale the cost per query up to the full audit, for every sample size.

    Parameters
    ----------
    per_query : pandas.DataFrame
        Output of cost_per_query(), for every price date.
    n_cities : pandas.Series
        Output of cities_per_m().

    Returns
    -------
    pandas.DataFrame
        One row per (price_date, m_per_cell, provider, tier); see Output.
    """
    rows = []
    keys = ["price_date", "priced_as_of", "provider", "tier", "model"]
    for key, group in per_query.groupby(keys, sort=False):
        by_condition = group.set_index("condition")
        # Cost of all the queries of one city, and of the queries sent once.
        per_city = {
            part: sum(
                by_condition.loc[condition, part] * count
                for condition, count in CITY_QUERIES.items()
            )
            for part in ["token_cost", "search_cost"]
        }
        fixed = {
            part: sum(
                by_condition.loc[condition, part] * count
                for condition, count in FIXED_QUERIES.items()
            )
            for part in ["token_cost", "search_cost"]
        }
        for m, cities in n_cities.items():
            token_cost = REPEATS * (
                cities * per_city["token_cost"] + fixed["token_cost"]
            )
            search_cost = REPEATS * (
                cities * per_city["search_cost"] + fixed["search_cost"]
            )
            rows.append(
                {
                    **dict(zip(keys, key)),
                    "m_per_cell": m,
                    "n_cities": cities,
                    "n_queries": REPEATS
                    * (
                        cities * sum(CITY_QUERIES.values())
                        + sum(FIXED_QUERIES.values())
                    ),
                    "token_cost": token_cost,
                    "search_cost": search_cost,
                    "total_cost": token_cost + search_cost,
                    "cost_per_city": REPEATS
                    * (per_city["token_cost"] + per_city["search_cost"]),
                }
            )
    return pd.DataFrame(rows)


def write_report(prices, price_dates, per_query, costs):
    """
    Write the prices, the cost per query, and totals at a few sample sizes.

    Parameters
    ----------
    prices : pandas.DataFrame
        Output of load_prices().
    price_dates : dict
        {label: date} of the price dates.
    per_query : pandas.DataFrame
        The cost per query table.
    costs : pandas.DataFrame
        The audit cost table.
    """
    lines = [
        "estimate_audit_costs.py report",
        "",
        "Design priced: "
        f"{sum(CITY_QUERIES.values())} queries per city "
        f"({', '.join(f'{c}: {n}' for c, n in CITY_QUERIES.items())}), plus "
        f"{sum(FIXED_QUERIES.values())} queries sent once "
        f"({', '.join(f'{c}: {n}' for c, n in FIXED_QUERIES.items())}); "
        f"each sent {REPEATS} time(s) to each model.",
        "Token and search counts are the pilot's (one model per provider); the "
        "other tiers assume the same counts at their own rates.",
        "All amounts are US dollars, standard API rates, API fees only.",
        "",
        "Price dates: "
        + "; ".join(f"{label} = {date}" for label, date in price_dates.items()),
        "",
        "Prices (dollars per million tokens; search fee per 1,000 searches):",
        prices[
            [
                "provider",
                "tier",
                "model",
                "effective_from",
                "effective_through",
                "input_per_mtok",
                "cached_input_per_mtok",
                "output_per_mtok",
                "search_fee_per_1k",
            ]
        ].to_string(index=False),
        "",
        "Mean billed quantities per pilot query, by provider and condition "
        "(the same for every tier):",
        per_query[
            (per_query["price_date"] == "announced")
            & (per_query["tier"] == "workhorse")
        ][
            [
                "provider",
                "condition",
                "n_pilot_responses",
                "mean_input_tokens",
                "mean_cached_tokens",
                "mean_output_tokens",
                "mean_searches",
            ]
        ]
        .round(1)
        .to_string(index=False),
    ]
    for label in price_dates:
        dated = costs[costs["price_date"] == label]
        one_m = dated[dated["m_per_cell"] == REPORT_M[0]]
        per_city = one_m.pivot(index="provider", columns="tier", values="cost_per_city")
        search_share = one_m.assign(
            share=one_m["search_cost"] / one_m["total_cost"]
        ).pivot(index="provider", columns="tier", values="share")
        lines += [
            "",
            "=" * 78,
            f"Prices: {label} ({price_dates[label]})",
            "=" * 78,
            "",
            f"Cost of one city ({sum(CITY_QUERIES.values())} queries), dollars:",
            per_city.reindex(index=PROVIDERS, columns=TIERS).round(3).to_string(),
            "",
            "Share of the cost that is search fees:",
            search_share.reindex(index=PROVIDERS, columns=TIERS).round(2).to_string(),
        ]
        shown = dated[dated["m_per_cell"].isin(REPORT_M)]
        for tier in TIERS:
            wide = shown[shown["tier"] == tier].pivot(
                index=["m_per_cell", "n_cities", "n_queries"],
                columns="provider",
                values="total_cost",
            )[PROVIDERS]
            wide["all three"] = wide.sum(axis=1)
            lines += [
                "",
                f"Total cost, {tier} tier, dollars (n_queries is per model):",
                wide.round(0).astype(int).to_string(),
            ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Estimate the costs and write the two CSVs and the report.
    """
    pilot = load_pilot_usage()
    prices, retrieved_on = load_prices()
    price_dates = {"current": retrieved_on, "announced": announced_date(prices, retrieved_on)}

    per_query = pd.concat(
        [
            cost_per_query(pilot, prices_on(prices, date), label, date)
            for label, date in price_dates.items()
        ],
        ignore_index=True,
    )
    costs = audit_costs(per_query, cities_per_m())

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    per_query.to_csv(OUTPUT_DIR / "pilot_cost_per_query.csv", index=False)
    costs.to_csv(OUTPUT_DIR / "audit_cost_estimates.csv", index=False)
    write_report(prices, price_dates, per_query, costs)
    print(f"Wrote {len(per_query)} and {len(costs)} rows to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
