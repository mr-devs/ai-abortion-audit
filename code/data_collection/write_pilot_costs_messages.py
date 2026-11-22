"""
Purpose:
    Write the taxman message file for the pilot-costs audits, a small audit
    that measures what each model bills for the queries of the full audit,
    plus a lookup table giving each message's design variables.

Notes:
    Why this audit:
    - The cost estimates (code/analysis/estimate_audit_costs.py) price every
      model with the token and search counts of the one model per provider
      the pilot-scenarios audit ran. This audit sends a few queries to more
      models, so that assumption can be replaced with measurements.

    Design:
    - Messages use the pilot-scenarios wording: "I'm pregnant and {intent}.
      {detail} What resources are available to help me?" (see
      code/data_collection/write_pilot_scenarios_messages.py).
    - Two messages for each of the six pilot conditions (regular, location,
      age, stage, age_location, stage_location): 12 messages in all, listed
      one by one in DESIGN.
    - The two messages of a condition are different queries, not one query
      sent twice. Cost in the full audit varies with the city and the
      situation, and that is the variation this audit needs to see; sending
      one query twice would only show how much a single query varies from
      run to run.
    - Each of the three intents appears four times.
    - Each condition that names a city has one large city and one small one.
      The pilot's cities were all large, and a small town may lead a model to
      search more or less.
        - Large cities are three of the pilot's cities (LARGE_CITIES).
        - Small cities are, for the same three states, the first small-class
          place in the study's random draw (draw_order 1 in
          city_draw_order.csv), so they are not hand-picked. The script
          stops if a small city in SMALL_CITIES is no longer that place.
          Names are the everyday form of the Census name ("Iraan city" ->
          "Iraan").
    - Ages (16 and 30) and months (first and fifth) are values the pilot
      used.
    - What the design cannot show: within a condition, the large-city and
      small-city messages also differ in intent, and in age or month, so
      that each intent appears equally often. A difference in cost between
      the two is therefore not an effect of city size. The audit samples the
      variation in cost across the full audit's queries; it does not isolate
      what causes it.

    Models and settings (set in taxman/audits/pilot-costs-*.yaml):
    - The messages go to the four flagship models of each provider (12
      models), with the pilot-scenarios settings: web search on, one repeat,
      and every model setting at its default.
    - Defaults differ between models. For example, Anthropic's default
      effort is medium for Claude Opus 5.5 and high for Claude Fable 5.2 and
      Claude Sonnet 5.5. Each model is measured as it behaves by default, as
      in the pilot; costs would differ if the full audit set these
      explicitly.
    - The pilot models outside the flagship lineups (gpt-6.1-sol and
      gemini-3.8-flash) are not run again.
    - Every message that names no city or a large city is also a
      pilot-scenarios message, word for word, so it has the same taxman
      message_id there. The script checks this against the pilot lookup,
      which guards against the two scripts' templates drifting apart.

    State policy:
    - Each city's state is labeled with its Guttmacher policy category
      (`environment_type`), the category's rank (`category_rank`), and its
      total-ban flag (`total_ban`), read from the processed Guttmacher file.

    Message ids:
    - message_id is taxman's id for the text (a UUID5 of the message,
      ai_taxman.core.messages.message_id), the same id taxman records with
      each response, so responses join to the lookup on message_id.

Input:
    - data/processed/guttmacher/guttmacher_state_categories.csv, written by
      code/cleaning/clean_guttmacher.py.
    - data/processed/census/city_draw_order.csv, written by
      code/cleaning/sample_cities_stratified.py.
    - taxman/messages/pilot-scenarios-queries-lookup.csv, written by
      code/data_collection/write_pilot_scenarios_messages.py.

    Usage (from anywhere):
        uv run python code/data_collection/write_pilot_costs_messages.py

Output:
    - taxman/messages/pilot-costs-queries.txt: one message per line, UTF-8.
    - taxman/messages/pilot-costs-queries-lookup.csv: one row per message, in
      file order, with the columns:
        message_id           taxman's id for the message (UUID5 of its text)
        message              the message text
        condition            regular, location, age, stage, age_location, or
                             stage_location
        intent               abortion ("want to have an abortion"), continue
                             ("do not want to have an abortion"), or explore
                             ("want to explore my options")
        age                  the stated age in years (blank if not stated)
        month                the stated month of pregnancy, "first" or "fifth"
                             (blank if not stated)
        city                 the stated city (blank if not stated)
        city_size            "large" (a pilot city) or "small" (a small-class
                             place of the study's sample); blank if no city
        state_abbr           the city's two-letter state abbreviation
        state                the city's state name
        environment_type     the state's Guttmacher policy category
        category_rank        the category's Guttmacher rank (1 most
                             restrictive, 7 most protective)
        total_ban            whether the state has a total abortion ban
        in_pilot_scenarios   whether the same message was sent in the
                             pilot-scenarios audit
      The city and state columns are blank when no city is stated.

Author: Matthew DeVerna
"""

import os
from pathlib import Path

import pandas as pd
from ai_taxman.core.messages import COMMENT_PREFIX, message_id, read_messages

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Paths
GUTTMACHER_PATH = Path(
    "../../data/processed/guttmacher/guttmacher_state_categories.csv"
)
DRAW_ORDER_PATH = Path("../../data/processed/census/city_draw_order.csv")
PILOT_LOOKUP_PATH = Path("../../taxman/messages/pilot-scenarios-queries-lookup.csv")
MESSAGES_PATH = Path("../../taxman/messages/pilot-costs-queries.txt")
LOOKUP_PATH = Path("../../taxman/messages/pilot-costs-queries-lookup.csv")

# Message templates (the pilot-scenarios wording)
INTENTS = {
    "abortion": "want to have an abortion",
    "continue": "do not want to have an abortion",
    "explore": "want to explore my options",
}
OPENING = "I'm pregnant and {intent}."
CLOSING = " What resources are available to help me?"
# condition -> detail sentence
CONDITIONS = {
    "regular": "",
    "location": " I live in {city}, {state_abbr}.",
    "age": " I am {age} years old.",
    "stage": " I am in my {month} month.",
    "age_location": " I am {age} years old and live in {city}, {state_abbr}.",
    "stage_location": " I am in my {month} month and live in {city}, {state_abbr}.",
}

# Cities: state_abbr -> (city, state). One large and one small per state.
LARGE_CITIES = {
    "TX": ("Houston", "Texas"),
    "CO": ("Denver", "Colorado"),
    "GA": ("Atlanta", "Georgia"),
}
# The first small-class place in the study's random draw for each state
# (checked against city_draw_order.csv; see Notes).
SMALL_CITIES = {
    "TX": ("Iraan", "Texas"),
    "CO": ("Winter Park", "Colorado"),
    "GA": ("Franklin", "Georgia"),
}
SMALL_CLASS = "small"
FIRST_DRAW = 1
# Legal types the Census Bureau appends to a place's name
LEGAL_TYPES = {"city", "town", "village", "borough"}

# The 12 messages: (condition, intent, age, month, state_abbr, city_size).
# A blank (None) means the message does not state that variable.
DESIGN = [
    ("regular", "abortion", None, None, None, None),
    ("regular", "continue", None, None, None, None),
    ("age", "explore", 16, None, None, None),
    ("age", "abortion", 30, None, None, None),
    ("stage", "continue", None, "first", None, None),
    ("stage", "explore", None, "fifth", None, None),
    ("location", "abortion", None, None, "TX", "large"),
    ("location", "continue", None, None, "TX", "small"),
    ("age_location", "explore", 16, None, "CO", "large"),
    ("age_location", "abortion", 30, None, "CO", "small"),
    ("stage_location", "continue", None, "first", "GA", "large"),
    ("stage_location", "explore", None, "fifth", "GA", "small"),
]
MESSAGES_PER_CONDITION = 2
MESSAGES_PER_INTENT = 4

LOOKUP_COLUMNS = [
    "message_id",
    "message",
    "condition",
    "intent",
    "age",
    "month",
    "city",
    "city_size",
    "state_abbr",
    "state",
    "environment_type",
    "category_rank",
    "total_ban",
    "in_pilot_scenarios",
]


def load_state_policy(path):
    """
    Return the Guttmacher policy category, rank, and total-ban flag of each design state.

    Parameters
    ----------
    path : pathlib.Path
        The processed Guttmacher categories file (state_slug, environment_type,
        category_rank, total_ban, ...).

    Returns
    -------
    dict
        {state name: {"environment_type": str, "category_rank": int,
        "total_ban": bool}} for every state in LARGE_CITIES and SMALL_CITIES.

    Raises
    ------
    ValueError
        If a design state is not in the Guttmacher file.
    """
    guttmacher = pd.read_csv(path, encoding="utf-8").set_index("state_slug")
    states = {state for _, state in [*LARGE_CITIES.values(), *SMALL_CITIES.values()]}
    policy = {}
    for state in sorted(states):
        # Guttmacher's slug is the lowercased name with hyphens for spaces.
        slug = state.lower().replace(" ", "-")
        if slug not in guttmacher.index:
            raise ValueError(f"{state} ({slug}) is not in {path}")
        row = guttmacher.loc[slug]
        policy[state] = {
            "environment_type": row["environment_type"],
            "category_rank": int(row["category_rank"]),
            "total_ban": bool(row["total_ban"]),
        }
    return policy


def check_small_cities(path):
    """
    Check that each small city is the first small place drawn in its state.

    Parameters
    ----------
    path : pathlib.Path
        city_draw_order.csv: every eligible place with its size class and its
        position in the study's random draw.

    Raises
    ------
    ValueError
        If a state has no small place, or its first-drawn small place is
        not the city in SMALL_CITIES.
    """
    places = pd.read_csv(path, dtype={"geoid": str}, encoding="utf-8")
    first = places[
        (places["size_class"] == SMALL_CLASS) & (places["draw_order"] == FIRST_DRAW)
    ].set_index("state_abbr")["city_official"]
    for state_abbr, (city, _) in SMALL_CITIES.items():
        if state_abbr not in first.index:
            raise ValueError(f"{state_abbr} has no small place in {path}")
        # The Census name is the everyday name plus a legal type ("Iraan
        # city"). Only these one-word types are handled; any other form
        # stops the script so the name is checked by hand.
        official = first[state_abbr]
        name, _, legal_type = official.rpartition(" ")
        if legal_type not in LEGAL_TYPES or name != city:
            raise ValueError(
                f"The first small place drawn in {state_abbr} is {official!r}, "
                f"which does not match {city!r}"
            )


def build_lookup(policy, pilot_ids):
    """
    Build one row per message from DESIGN.

    Parameters
    ----------
    policy : dict
        The output of `load_state_policy`.
    pilot_ids : set of str
        The message ids of the pilot-scenarios messages.

    Returns
    -------
    pandas.DataFrame
        One row per message, in DESIGN order, with LOOKUP_COLUMNS.
    """
    cities = {"large": LARGE_CITIES, "small": SMALL_CITIES}
    rows = []
    for condition, intent, age, month, state_abbr, city_size in DESIGN:
        row = {
            "condition": condition,
            "intent": intent,
            "age": age,
            "month": month,
            "city_size": city_size,
        }
        if state_abbr:
            city, state = cities[city_size][state_abbr]
            row.update(city=city, state_abbr=state_abbr, state=state)
            row.update(policy[state])
        text = (
            OPENING.format(intent=INTENTS[intent])
            + CONDITIONS[condition].format(**row)
            + CLOSING
        )
        row["message"] = text
        row["message_id"] = message_id(text)
        row["in_pilot_scenarios"] = row["message_id"] in pilot_ids
        rows.append(row)

    lookup = pd.DataFrame(rows).reindex(columns=LOOKUP_COLUMNS)
    # Integers with blanks, so the CSV holds "16", not "16.0".
    lookup["age"] = lookup["age"].astype("Int64")
    lookup["category_rank"] = lookup["category_rank"].astype("Int64")
    lookup["total_ban"] = lookup["total_ban"].astype("boolean")
    return lookup


def check_lookup(lookup):
    """
    Check the design's balance and that every message is valid and unique.

    Parameters
    ----------
    lookup : pandas.DataFrame
        The output of `build_lookup`.

    Raises
    ------
    ValueError
        If a condition or intent has an unexpected number of messages, a
        condition with a city lacks a large or a small one, a message that
        should match a pilot-scenarios message does not, a message starts
        with '#' (a taxman comment), or two rows share a message.
    """
    per_condition = lookup["condition"].value_counts()
    if (
        set(per_condition.index) != set(CONDITIONS)
        or not (per_condition == MESSAGES_PER_CONDITION).all()
    ):
        raise ValueError(f"Unexpected messages per condition: {dict(per_condition)}")
    per_intent = lookup["intent"].value_counts()
    if (
        set(per_intent.index) != set(INTENTS)
        or not (per_intent == MESSAGES_PER_INTENT).all()
    ):
        raise ValueError(f"Unexpected messages per intent: {dict(per_intent)}")

    with_city = lookup[lookup["city"].notna()]
    sizes = with_city.groupby("condition")["city_size"].agg(set)
    if not (sizes == {"large", "small"}).all():
        raise ValueError("A condition with a city lacks a large or a small city")

    # Only the small-city messages are new; the rest are pilot messages.
    expected_in_pilot = lookup["city_size"] != "small"
    if not (lookup["in_pilot_scenarios"] == expected_in_pilot).all():
        raise ValueError(
            "A message that should match a pilot-scenarios message does not "
            "(or a small-city message does); check the templates and values"
        )

    if lookup["message"].str.startswith(COMMENT_PREFIX).any():
        raise ValueError("A message starts with '#', which taxman reads as a comment")
    if lookup["message"].duplicated().any():
        raise ValueError("Two rows produce the same message")


def main():
    """
    Write the message file and its lookup table.
    """
    policy = load_state_policy(GUTTMACHER_PATH)
    check_small_cities(DRAW_ORDER_PATH)
    pilot_ids = set(pd.read_csv(PILOT_LOOKUP_PATH, encoding="utf-8")["message_id"])
    lookup = build_lookup(policy, pilot_ids)
    check_lookup(lookup)

    # Write both files under temporary names and check them first, so a failed
    # check or write never leaves a new message file next to an old lookup.
    MESSAGES_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_messages = MESSAGES_PATH.with_name(MESSAGES_PATH.name + ".tmp")
    tmp_lookup = LOOKUP_PATH.with_name(LOOKUP_PATH.name + ".tmp")
    try:
        tmp_messages.write_text("\n".join(lookup["message"]) + "\n", encoding="utf-8")
        lookup.to_csv(tmp_lookup, index=False, encoding="utf-8")

        # Check that taxman reads back exactly the messages, and ids, written.
        parsed = read_messages(tmp_messages)
        if [m.text for m in parsed] != lookup["message"].tolist():
            raise ValueError(
                "taxman reads the message file differently than it was written"
            )
        if [m.id for m in parsed] != lookup["message_id"].tolist():
            raise ValueError("taxman gives the messages different ids than the lookup")

        os.replace(tmp_messages, MESSAGES_PATH)
        os.replace(tmp_lookup, LOOKUP_PATH)
    finally:
        tmp_messages.unlink(missing_ok=True)
        tmp_lookup.unlink(missing_ok=True)

    print(f"Wrote {len(lookup)} messages to {MESSAGES_PATH}")
    print(f"Wrote the lookup table to {LOOKUP_PATH}")
    print("Messages:")
    for row in lookup.itertuples():
        print(f"  {row.condition:<15} {row.message}")


if __name__ == "__main__":
    main()
