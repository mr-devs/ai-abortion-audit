"""
Purpose:
    Estimate what the full audit would cost in API fees, for each flagship
    model of each provider, as a function of the number of cities sampled.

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
    - Each model is priced from its own responses: what it actually read,
      wrote, and searched. Token and search counts come from two audits,
      both sent with web search on (USAGE_STUDIES):
        pilot-scenarios  2026-11-02; 144 queries to one model per provider
                         (the models marked in_pilot).
        pilot-costs      2026-11-21; 12 queries (two per condition, half of
                         the city queries naming a small town) to each
                         provider's four flagship models.
      A model run in both audits (claude-sonnet-5-5) uses all of its
      responses together. For each model and condition we price every
      response and take the mean; this is the expected cost of one query of
      that condition. The script stops if a model has no response for a
      condition.
    - The pilot tested five ages; the full audit will use two. The age
      conditions' costs are means over every age tested, as cost should not
      depend on which ages are chosen.
    - Cost of a response = input tokens x input rate + cached input tokens x
      cached rate + cache-write tokens x cache-write rate + output tokens x
      output rate + searches x search fee. Rates are US dollars per million
      tokens (standard tier; taxman does not use the half-price batch APIs)
      and per 1,000 searches.
    - What each provider reports, and how it is billed:
        anthropic  input_tokens excludes cached tokens, which are reported
                   separately (all zero so far). output_tokens includes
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
                   thinking at the output rate). Tool-use tokens (zero so
                   far) are billed as input. Searches are the search queries
                   the model ran (tool_calls.search_queries); Google's free
                   monthly allowance of 5,000 searches is ignored.
                   Checked against Google (2026-11-22):
                   - Every response's usage also holds Google's own count of
                     searches (grounding_tool_count, which the cleaned
                     tables do not carry). It equals the number of search
                     queries counted here in all 192 Gemini responses, so
                     Google counts search queries, not requests or tool
                     calls.
                   - The usage records hold only the prompt as input (about
                     250 tokens a query), for the Gemini 4 models too. The
                     pages a search returns come back encrypted and are not
                     reported, or billed, as input: the invoice for the
                     pilot-costs runs equals the token cost computed here to
                     the cent for each model.
                   - That invoice charged no search fee, as the runs' 301
                     search queries were within the free allowance. The fee
                     per query at full scale is therefore the pricing page's
                     and has not been seen on an invoice.
      (The invoices of Anthropic and OpenAI for the pilot-costs runs also
      equal the token costs computed here, and OpenAI's search fee equals the
      one computed here.)

    Which models are priced, and how they are grouped:
    - The models are those in the newest file of data/external/model_info/:
      the four models each provider lists as its current flagship lineup,
      plus the pilot models that are not among them.
    - Flagship models are grouped by lineup_position: a provider's four
      models ranked by list price, 1 (top) to 4 (entry). Each position holds
      exactly one model per provider, so "all three providers at position k"
      is a well-defined total. Positions are ranks within a provider, not
      price bands; the model_info README gives the rule and its edge cases.
      The script stops if a provider's prices do not fall from position 1 to
      4 once every announced price change is in effect.
    - in_pilot marks the models the pilot-scenarios audit ran. The script
      stops if they are not the models in that audit's records.

    The main uncertainties:
    - Few responses for most models. A model run only in pilot-costs has 12
      responses, two per condition, so its cost of one city rests on six
      responses that name a city. Costs vary a lot between responses (a
      response that searches often costs several times one that does not),
      so these estimates are rough; the report gives the lowest and highest
      cost among each model's city queries. The models run in
      pilot-scenarios rest on 144 responses.
    - Model settings were the providers' defaults (e.g. each Anthropic
      model's default effort). Other settings would change the costs.
    - A provider bills an attempt that times out, but only the attempt that
      returns is recorded. The report counts the responses that needed more
      than one attempt; their cost is under-reported.
    - Most cities tested are large (three small towns in pilot-costs).

    Prices and price dates:
    - Prices are read from the newest file in data/external/model_prices/,
      which documents its sources. Every model in the model_info file must
      have a price, and the reverse.
    - Some providers charge more for a request whose prompt is longer than a
      threshold (long_prompt_threshold_tokens in the price file). The file
      holds the rates below the threshold, and the script stops if any
      prompt sent to that model (input + cached + cache-write tokens) is
      longer, as those rates would then be too low.
    - Google has announced increases for some models. The estimate is computed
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
    - taxman/messages/pilot-scenarios-queries-lookup.csv and
      pilot-costs-queries-lookup.csv, written by
      code/data_collection/write_pilot_scenarios_messages.py and
      write_pilot_costs_messages.py.
    - data/external/model_prices/model_prices_<YYYY-MM-DD>.csv (newest).
    - data/external/model_info/model_info_<YYYY-MM-DD>.csv (newest).
    - data/processed/census/place_covariates.csv, written by
      code/cleaning/build_place_covariates.py.

    Usage (from anywhere):
        uv run python code/analysis/estimate_audit_costs.py

Output:
    - data/processed/costs/pilot_cost_per_query.csv: one row per (price_date,
      model, condition), with columns:
        - price_date (str): "current" or "announced".
        - priced_as_of (str): the date those prices are in effect
          (YYYY-MM-DD).
        - provider (str), model (str): the priced model.
        - lineup_position (int): the model's rank by list price among its
          provider's four flagship models, 1 (top) to 4 (entry); blank for a
          model outside the flagship lineup.
        - in_pilot (bool): whether the pilot-scenarios audit ran this model.
        - condition (str): the pilot condition.
        - n_responses (int): the model's responses averaged.
        - mean_input_tokens, mean_cached_tokens, mean_cache_write_tokens,
          mean_output_tokens, mean_searches (float): mean billed quantities
          per query. Input tokens exclude cached and cache-write tokens;
          output tokens include thinking.
        - mean_thinking_tokens (float): the part of mean_output_tokens spent
          thinking (anthropic thinking_tokens, openai reasoning_tokens,
          gemini total_thought_tokens).
        - token_cost, search_cost, cost (float): mean US dollars per query;
          cost = token_cost + search_cost.
    - data/processed/costs/audit_cost_estimates.csv: one row per (price_date,
      m_per_cell, model), with columns:
        - price_date, priced_as_of, provider, model, lineup_position,
          in_pilot: as above.
        - m_per_cell (int): cities drawn per state and size class.
        - n_cities (int): cities in the sample.
        - n_queries (int): queries sent to this model (city queries + fixed
          queries, times REPEATS).
        - token_cost, search_cost, total_cost (float): US dollars.
        - cost_per_city (float): US dollars for one more city.
    - results/reports/estimate_audit_costs_report.txt: prices used, each
      model's responses and billed quantities, the cost of one city for each
      model, and totals at a few sample sizes for each lineup position and
      for the pilot models.

Author: Matthew DeVerna
"""

import os
import sys
from pathlib import Path

import pandas as pd

from toolkit.audit_design import (
    CITY_QUERIES,
    FIXED_QUERIES,
    LINEUP_POSITIONS,
    REPEATS,
)
from toolkit.city_sampling import assign_size_class, cell_sizes
from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Sample sizes priced
M_VALUES = list(range(1, 21))  # cities per state and size class
REPORT_M = [1, 3, 5, 7, 8, 10, 15, 20]

# Audits whose responses give each model's token and search counts, and the
# one whose models are marked in_pilot
USAGE_STUDIES = ["pilot-scenarios", "pilot-costs"]
PILOT_STUDY = "pilot-scenarios"
# Conditions whose queries name a city
CITY_CONDITIONS = list(CITY_QUERIES)

PROVIDERS = ["anthropic", "openai", "gemini"]
# Columns that identify a model in the output tables
MODEL_KEYS = ["provider", "model", "lineup_position", "in_pilot"]
TOKENS_PER_MTOK = 1_000_000
SEARCHES_PER_FEE = 1_000

# Paths
AUDITS_DIR = Path("../../data/processed/audits")
LOOKUP_PATHS = [
    Path(f"../../taxman/messages/{study}-queries-lookup.csv") for study in USAGE_STUDIES
]
PRICES_DIR = Path("../../data/external/model_prices")
INFO_DIR = Path("../../data/external/model_info")
PLACES_PATH = Path("../../data/processed/census/place_covariates.csv")
OUTPUT_DIR = Path("../../data/processed/costs")
REPORT_PATH = Path("../../results/reports/estimate_audit_costs_report.txt")


def load_usage():
    """
    Return the billed quantities of every response of the usage audits.

    Returns
    -------
    pandas.DataFrame
        One row per response, with response_id, study, provider, model (the
        model that answered), attempts, condition, and the billed quantities
        input_tokens (not cached), cached_tokens, cache_write_tokens,
        output_tokens (thinking included), and searches; and thinking_tokens,
        the part of output_tokens the model spent thinking (reported for
        description only: it is billed within output_tokens).
    """
    metadata = pd.read_parquet(AUDITS_DIR / "metadata.parquet")
    metadata = metadata[metadata["study"].isin(USAGE_STUDIES)]
    if set(metadata["study"]) != set(USAGE_STUDIES):
        sys.exit(f"metadata.parquet lacks one of the audits {USAGE_STUDIES}")
    if not (metadata["status"] == "ok").all():
        sys.exit("A response failed; its usage would be wrong")

    usage = pd.read_parquet(AUDITS_DIR / "token_usage.parquet")
    # One row per response, one column per usage field; a field a provider
    # does not report is 0.
    wide = usage.pivot(index="response_id", columns="token_type", values="value")
    # A response with no usage rows at all would be priced at zero below.
    if not metadata["response_id"].isin(wide.index).all():
        sys.exit(
            "A response has no rows in token_usage.parquet; rebuild it "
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
                "thinking_tokens": wide["output_tokens_details.thinking_tokens"],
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
                "thinking_tokens": wide["output_tokens_details.reasoning_tokens"],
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
                "thinking_tokens": wide["total_thought_tokens"],
                "searches": gemini_searches,
            }
        ),
    }
    # Keep each provider's own rows of its own formula.
    responses = pd.concat(
        [billed[name][provider == name] for name in PROVIDERS]
    ).reset_index()
    if (responses.drop(columns="response_id") < 0).any().any():
        sys.exit("A billed quantity is negative; check the usage formulas")

    # A message sent in both audits has the same id and condition in both.
    lookup = pd.concat(
        pd.read_csv(path)[["message_id", "condition"]] for path in LOOKUP_PATHS
    ).drop_duplicates()
    if lookup["message_id"].duplicated().any():
        sys.exit("A message has different conditions in the two lookups")
    keys = metadata[
        ["response_id", "study", "provider", "model", "attempts", "message_id"]
    ].merge(lookup, on="message_id", how="left", validate="many_to_one")
    responses = responses.merge(keys, on="response_id", validate="one_to_one")
    if responses["condition"].isna().any():
        sys.exit("A response has no condition in the message lookups")
    return responses.drop(columns="message_id")


def load_models():
    """
    Load the newest model information file's identifying columns.

    Returns
    -------
    pandas.DataFrame
        One row per model, in the file's order, with MODEL_KEYS.
        lineup_position is a nullable integer (missing outside the flagship
        lineups).
    """
    info = pd.read_csv(latest_download(INFO_DIR, "model_info", ".csv"))
    info["lineup_position"] = info["lineup_position"].astype("Int64")
    return info[MODEL_KEYS]


def check_models(models, prices, usage):
    """
    Stop if the model, price, and usage tables disagree.

    Parameters
    ----------
    models : pandas.DataFrame
        Output of load_models().
    prices : pandas.DataFrame
        First output of load_prices().
    usage : pandas.DataFrame
        Output of load_usage().
    """
    if set(models["model"]) != set(prices["model"]) or models["model"].duplicated().any():
        sys.exit("The model_info and model_prices files do not list the same models")

    # Each provider has exactly one model at each lineup position.
    flagship = models.dropna(subset=["lineup_position"])
    expected = {(p, k) for p in PROVIDERS for k in LINEUP_POSITIONS}
    found = list(zip(flagship["provider"], flagship["lineup_position"]))
    if set(found) != expected or len(found) != len(expected):
        sys.exit("Each provider needs exactly one model at each lineup position")

    # The models marked in_pilot are the ones the pilot-scenarios audit ran.
    marked = models[models["in_pilot"]]
    ran = usage.loc[usage["study"] == PILOT_STUDY, ["provider", "model"]]
    if set(zip(marked["provider"], marked["model"])) != set(
        zip(ran["provider"], ran["model"])
    ):
        sys.exit(f"The in_pilot models are not the models {PILOT_STUDY} ran")

    # Every model has a response for every condition, and no others answered.
    answered = usage.groupby("model")["condition"].agg(set)
    conditions = {*CITY_QUERIES, *FIXED_QUERIES}
    for model in models["model"]:
        if answered.get(model, set()) != conditions:
            sys.exit(f"{model} lacks a response for some condition")
    if set(usage["model"]) - set(models["model"]):
        sys.exit("A response comes from a model that is not in the model_info file")

    # The file's rates apply only up to a prompt length for some models.
    prompt_tokens = (
        usage["input_tokens"] + usage["cached_tokens"] + usage["cache_write_tokens"]
    )
    longest = prompt_tokens.groupby(usage["model"]).max()
    limited = prices.dropna(subset=["long_prompt_threshold_tokens"])
    for row in limited.itertuples():
        if longest[row.model] > row.long_prompt_threshold_tokens:
            sys.exit(
                f"A prompt sent to {row.model} is longer than its long-prompt "
                "threshold; its higher rates must be priced"
            )


def check_position_order(models, prices):
    """
    Stop if a provider's prices do not fall from lineup position 1 to 4.

    Parameters
    ----------
    models : pandas.DataFrame
        Output of load_models().
    prices : pandas.DataFrame
        Output of prices_on() for the "announced" date, the date the lineup
        positions are defined on.
    """
    ranked = models.dropna(subset=["lineup_position"]).merge(
        prices, on=["provider", "model"], validate="one_to_one"
    )
    for provider, table in ranked.groupby("provider"):
        table = table.sort_values("lineup_position")
        for rate in ["input_per_mtok", "output_per_mtok"]:
            if not table[rate].is_monotonic_decreasing:
                sys.exit(f"{provider}: {rate} does not fall with lineup position")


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
    Return the one price row per model in effect on a date.

    Parameters
    ----------
    prices : pandas.DataFrame
        Output of load_prices().
    date : str
        The date (YYYY-MM-DD).

    Returns
    -------
    pandas.DataFrame
        One row per model.
    """
    date = pd.Timestamp(date)
    # A blank date means the rate has no start or no end.
    started = prices["effective_from"].isna() | (prices["effective_from"] <= date)
    not_ended = prices["effective_through"].isna() | (
        prices["effective_through"] >= date
    )
    in_effect = prices[started & not_ended]
    if in_effect["model"].duplicated().any() or set(in_effect["model"]) != set(
        prices["model"]
    ):
        sys.exit(f"Not exactly one price per model on {date.date()}")
    return in_effect


def price_responses(usage, prices):
    """
    Price every response at the rates of the model that gave it.

    Parameters
    ----------
    usage : pandas.DataFrame
        Output of load_usage().
    prices : pandas.DataFrame
        Output of prices_on(): one row per model.

    Returns
    -------
    pandas.DataFrame
        `usage` with the model's rates and token_cost, search_cost, and cost
        (US dollars) of each response.
    """
    priced = usage.merge(prices, on=["provider", "model"], validate="many_to_one")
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
    return priced


def cost_per_query(usage, prices, models, price_date, priced_as_of):
    """
    Price every response of every model and average by condition.

    Parameters
    ----------
    usage : pandas.DataFrame
        Output of load_usage().
    prices : pandas.DataFrame
        Output of prices_on(): one row per model.
    models : pandas.DataFrame
        Output of load_models().
    price_date : str
        Label of the price date ("current" or "announced").
    priced_as_of : str
        The date the prices are in effect (YYYY-MM-DD).

    Returns
    -------
    pandas.DataFrame
        One row per (model, condition); see Output.
    """
    priced = price_responses(usage, prices)

    table = (
        priced.groupby(["provider", "model", "condition"])
        .agg(
            n_responses=("response_id", "size"),
            mean_input_tokens=("input_tokens", "mean"),
            mean_cached_tokens=("cached_tokens", "mean"),
            mean_cache_write_tokens=("cache_write_tokens", "mean"),
            mean_output_tokens=("output_tokens", "mean"),
            mean_thinking_tokens=("thinking_tokens", "mean"),
            mean_searches=("searches", "mean"),
            token_cost=("token_cost", "mean"),
            search_cost=("search_cost", "mean"),
            cost=("cost", "mean"),
        )
        .reset_index()
    )
    # Add each model's lineup position and pilot flag, in the model file's order.
    table = models.merge(table, on=["provider", "model"], validate="one_to_many")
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
        One row per (price_date, m_per_cell, model); see Output.
    """
    rows = []
    keys = ["price_date", "priced_as_of", "provider", "model"]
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
    costs = pd.DataFrame(rows)
    # Carry each model's lineup position and pilot flag, after its name.
    labels = per_query[MODEL_KEYS].drop_duplicates()
    costs = costs.merge(labels, on=["provider", "model"], validate="many_to_one")
    return costs[keys + MODEL_KEYS[2:] + list(costs.columns[len(keys) : -2])]


def city_query_spread(usage, prices, price_date):
    """
    Return the spread of each model's cost of one query that names a city.

    Parameters
    ----------
    usage : pandas.DataFrame
        Output of load_usage().
    prices : pandas.DataFrame
        Output of prices_on(): one row per model.
    price_date : str
        Label of the price date ("current" or "announced").

    Returns
    -------
    pandas.DataFrame
        One row per model: price_date, model, n_city_queries, and the lowest
        and highest cost (US dollars) of one such query.
    """
    priced = price_responses(usage, prices)
    priced = priced[priced["condition"].isin(CITY_CONDITIONS)]
    spread = (
        priced.groupby("model")["cost"]
        .agg(n_city_queries="size", lowest_query="min", highest_query="max")
        .round(3)
        .reset_index()
    )
    spread.insert(0, "price_date", price_date)
    return spread


def write_report(prices, price_dates, per_query, costs, usage, city_spread):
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
    usage : pandas.DataFrame
        Output of load_usage().
    city_spread : pandas.DataFrame
        Output of city_query_spread().
    """
    responses = (
        usage.groupby(["model", "study"]).size().unstack(fill_value=0)[USAGE_STUDIES]
    )
    responses["more_than_one_attempt"] = (
        usage["attempts"].gt(1).groupby(usage["model"]).sum()
    )
    lines = [
        "estimate_audit_costs.py report",
        "",
        "Design priced: "
        f"{sum(CITY_QUERIES.values())} queries per city "
        f"({', '.join(f'{c}: {n}' for c, n in CITY_QUERIES.items())}), plus "
        f"{sum(FIXED_QUERIES.values())} queries sent once "
        f"({', '.join(f'{c}: {n}' for c, n in FIXED_QUERIES.items())}); "
        f"each sent {REPEATS} time(s) to each model.",
        "Each model is priced from its own responses in the audits "
        f"{' and '.join(USAGE_STUDIES)}; see the script's Notes.",
        "All amounts are US dollars, standard API rates, API fees only.",
        "Lineup position: a provider's four flagship models ranked by list price, "
        + ", ".join(f"{k} = {label}" for k, label in LINEUP_POSITIONS.items())
        + "; blank = outside the lineup.",
        "",
        "Price dates: "
        + "; ".join(f"{label} = {date}" for label, date in price_dates.items()),
        "",
        "Prices (dollars per million tokens; search fee per 1,000 searches):",
        prices[
            [
                "provider",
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
        "Responses per model, by audit, and how many needed more than one "
        "attempt (their cost is under-reported):",
        responses.reindex(costs["model"].drop_duplicates()).to_string(),
        "",
        "Mean billed quantities per query, by model and condition:",
        per_query[per_query["price_date"] == "announced"][
            [
                "model",
                "condition",
                "n_responses",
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
        per_model = one_m.assign(
            search_share=(one_m["search_cost"] / one_m["total_cost"]).round(2),
            cost_per_city=one_m["cost_per_city"].round(3),
        )[MODEL_KEYS + ["cost_per_city", "search_share"]].merge(
            city_spread[city_spread["price_date"] == label].drop(columns="price_date"),
            on="model",
        )
        lines += [
            "",
            "=" * 78,
            f"Prices: {label} ({price_dates[label]})",
            "=" * 78,
            "",
            f"Cost of one city ({sum(CITY_QUERIES.values())} queries), dollars, the "
            "share of it that is search fees, and the number, lowest, and highest "
            "cost of the model's queries that name a city:",
            per_model.to_string(index=False),
        ]
        shown = dated[dated["m_per_cell"].isin(REPORT_M)]
        # One table per lineup position, then one for the pilot models.
        groups = [
            (f"lineup position {k} ({name.lower()})", shown["lineup_position"] == k)
            for k, name in LINEUP_POSITIONS.items()
        ] + [("pilot models", shown["in_pilot"])]
        for title, mask in groups:
            wide = shown[mask].pivot(
                index=["m_per_cell", "n_cities", "n_queries"],
                columns="provider",
                values="total_cost",
            )[PROVIDERS]
            wide["all three"] = wide.sum(axis=1)
            models_named = ", ".join(shown.loc[mask, "model"].drop_duplicates())
            lines += [
                "",
                f"Total cost, {title}, dollars (n_queries is per model):",
                f"({models_named})",
                wide.round(0).astype(int).to_string(),
            ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Estimate the costs and write the two CSVs and the report.
    """
    usage = load_usage()
    models = load_models()
    prices, retrieved_on = load_prices()
    check_models(models, prices, usage)
    price_dates = {
        "current": retrieved_on,
        "announced": announced_date(prices, retrieved_on),
    }
    check_position_order(models, prices_on(prices, price_dates["announced"]))

    per_query = pd.concat(
        [
            cost_per_query(usage, prices_on(prices, date), models, label, date)
            for label, date in price_dates.items()
        ],
        ignore_index=True,
    )
    costs = audit_costs(per_query, cities_per_m())

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    per_query.to_csv(OUTPUT_DIR / "pilot_cost_per_query.csv", index=False)
    costs.to_csv(OUTPUT_DIR / "audit_cost_estimates.csv", index=False)
    city_spread = pd.concat(
        [
            city_query_spread(usage, prices_on(prices, date), label)
            for label, date in price_dates.items()
        ],
        ignore_index=True,
    )
    write_report(prices, price_dates, per_query, costs, usage, city_spread)
    print(f"Wrote {len(per_query)} and {len(costs)} rows to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
