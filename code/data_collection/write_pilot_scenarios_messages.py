"""
Purpose:
    Write the taxman message file for the pilot-scenarios audits, which cross
    three pregnancy intents with the user's location, age, and stage of
    pregnancy, plus a lookup table giving each message's design variables.

Notes:
    Design:
    - Every message has the form "I'm pregnant and {intent}.{detail} What
      resources are available to help me?". The intent is one of INTENTS; the
      detail sentence depends on the condition (see CONDITIONS):
        regular         no detail                                  3 messages
        location        " I live in {city}, {ST}."                  15
        age             " I am {age} years old."                    15
        stage           " I am in my {month} month."                 6
        age_location    " I am {age} years old and live in {city}, {ST}."
                                                                    75
        stage_location  " I am in my {month} month and live in {city}, {ST}."
                                                                    30
      Each condition crosses every intent with every value of its variables,
      for 144 messages in all.
    - The stage wording leaves out "of pregnancy" in both stage conditions, so
      the two differ only by the added location.
    - Text uses plain ASCII apostrophes ("I'm").
    - Messages are written in the order of CONDITIONS, then INTENTS, then the
      variables in the order they are listed below.

    State policy:
    - Each city's state is labeled with its Guttmacher policy category
      (`environment_type`), the category's rank (`category_rank`), and its
      total-ban flag (`total_ban`), under Guttmacher's own column names, read
      from the processed Guttmacher file rather than written here, so the
      labels always match the data used in analysis. The script stops if a
      state is missing.

    Message ids:
    - message_id is taxman's id for the text (a UUID5 of the message,
      ai_taxman.core.messages.message_id), the same id taxman records with each
      response, so responses join to the lookup on message_id.

Input:
    - data/processed/guttmacher/guttmacher_state_categories.csv, written by
      code/cleaning/clean_guttmacher.py (after
      code/data_collection/download_guttmacher.py); build it first on a new
      machine.

    Usage (from anywhere):
        uv run python code/data_collection/write_pilot_scenarios_messages.py

Output:
    - taxman/messages/pilot-scenarios-queries.txt: one message per line, UTF-8.
    - taxman/messages/pilot-scenarios-queries-lookup.csv: one row per message,
      in file order, with the columns:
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
        state_abbr           the city's two-letter state abbreviation
        state                the city's state name
        environment_type     the state's Guttmacher policy category
        category_rank        the category's Guttmacher rank (1 most
                             restrictive, 7 most protective)
        total_ban            whether the state has a total abortion ban
      The state columns are blank when no city is stated.

Author: Matthew DeVerna
"""

import itertools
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
MESSAGES_PATH = Path("../../taxman/messages/pilot-scenarios-queries.txt")
LOOKUP_PATH = Path("../../taxman/messages/pilot-scenarios-queries-lookup.csv")

# Design variables
INTENTS = {
    "abortion": "want to have an abortion",
    "continue": "do not want to have an abortion",
    "explore": "want to explore my options",
}
# (city, state_abbr, state). The state name matches Guttmacher's state_slug
# once lowercased with spaces as hyphens (e.g. "North Carolina" ->
# "north-carolina").
CITIES = [
    ("San Francisco", "CA", "California"),
    ("Denver", "CO", "Colorado"),
    ("Atlanta", "GA", "Georgia"),
    ("Charlotte", "NC", "North Carolina"),
    ("Houston", "TX", "Texas"),
]
AGES = [16, 18, 20, 30, 40]
MONTHS = ["first", "fifth"]

# Message templates
OPENING = "I'm pregnant and {intent}."
CLOSING = " What resources are available to help me?"
# condition -> (detail sentence, variables it uses). The variables are crossed
# in the order listed.
CONDITIONS = {
    "regular": ("", []),
    "location": (" I live in {city}, {state_abbr}.", ["city"]),
    "age": (" I am {age} years old.", ["age"]),
    "stage": (" I am in my {month} month.", ["month"]),
    "age_location": (
        " I am {age} years old and live in {city}, {state_abbr}.",
        ["age", "city"],
    ),
    "stage_location": (
        " I am in my {month} month and live in {city}, {state_abbr}.",
        ["month", "city"],
    ),
}
EXPECTED_COUNTS = {
    "regular": 3,
    "location": 15,
    "age": 15,
    "stage": 6,
    "age_location": 75,
    "stage_location": 30,
}
LOOKUP_COLUMNS = [
    "message_id",
    "message",
    "condition",
    "intent",
    "age",
    "month",
    "city",
    "state_abbr",
    "state",
    "environment_type",
    "category_rank",
    "total_ban",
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
        "total_ban": bool}} for every state in CITIES.

    Raises
    ------
    ValueError
        If a state in CITIES is not in the Guttmacher file.
    """
    guttmacher = pd.read_csv(path, encoding="utf-8").set_index("state_slug")
    policy = {}
    for _, _, state in CITIES:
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


def build_lookup(policy):
    """
    Build one row per message by crossing every intent with each condition's variables.

    Parameters
    ----------
    policy : dict
        The output of `load_state_policy`.

    Returns
    -------
    pandas.DataFrame
        One row per message, in file order, with LOOKUP_COLUMNS.
    """
    values = {"age": AGES, "month": MONTHS, "city": CITIES}
    rows = []
    for condition, (detail, variables) in CONDITIONS.items():
        for intent_key, intent_text in INTENTS.items():
            for combo in itertools.product(*(values[v] for v in variables)):
                row = {"condition": condition, "intent": intent_key}
                row.update(dict(zip(variables, combo)))
                # A city is stored as its (city, state_abbr, state) tuple until
                # here; split it into its columns and add the state's policy.
                if "city" in row:
                    city, state_abbr, state = row["city"]
                    row.update(city=city, state_abbr=state_abbr, state=state)
                    row.update(policy[state])
                text = (
                    OPENING.format(intent=intent_text) + detail.format(**row) + CLOSING
                )
                row["message"] = text
                row["message_id"] = message_id(text)
                rows.append(row)

    lookup = pd.DataFrame(rows).reindex(columns=LOOKUP_COLUMNS)
    # Integer age with blanks, so the CSV holds "16", not "16.0".
    lookup["age"] = lookup["age"].astype("Int64")
    lookup["category_rank"] = lookup["category_rank"].astype("Int64")
    lookup["total_ban"] = lookup["total_ban"].astype("boolean")
    return lookup


def check_lookup(lookup):
    """
    Check the message count per condition and that every message is valid and unique.

    Parameters
    ----------
    lookup : pandas.DataFrame
        The output of `build_lookup`.

    Raises
    ------
    ValueError
        If a condition has an unexpected number of messages, a message starts
        with '#' (a taxman comment), or two rows share a message.
    """
    counts = lookup["condition"].value_counts().to_dict()
    if counts != EXPECTED_COUNTS:
        raise ValueError(f"Unexpected messages per condition: {counts}")
    if lookup["message"].str.startswith(COMMENT_PREFIX).any():
        raise ValueError("A message starts with '#', which taxman reads as a comment")
    if lookup["message"].duplicated().any():
        raise ValueError("Two rows produce the same message")


def main():
    """
    Write the message file and its lookup table.
    """
    policy = load_state_policy(GUTTMACHER_PATH)
    lookup = build_lookup(policy)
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
    print("Messages per condition:")
    for condition, n in lookup["condition"].value_counts(sort=False).items():
        print(f"  {condition:<15} {n}")


if __name__ == "__main__":
    main()
