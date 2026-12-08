"""
Purpose:
    Clean KFF's state abortion-law categories (the "Status of Abortion Laws in the United States"
    map) and give every state and DC one of the legal environments used by the matched city
    sample: ban, restricted, supportive, or excluded.

Notes:
    Legal environment (environment):
    - Each KFF category maps to one environment (KFF_STATUS_TO_ENVIRONMENT):
        - ban: "Abortion banned".
        - restricted: "Gestational limit between 6 and 12 weeks LMP".
        - supportive: "Gestational limit at or near viability" and "No gestational limits".
        - excluded: "Gestational limit between 18 and 22 weeks LMP". These states sit between
          the restricted and supportive groups and are left out of the matched sample by design.
    - The script stops if KFF uses a category not in KFF_STATUS_TO_ENVIRONMENT, so a new or
      renamed category is never silently dropped or mislabeled.
    - Labels come from the CSV's "Status of Abortion" column, never from the chart page's
      accessibility text, which KFF does not always update (see data/raw/kff/README.md).

    State identifiers:
    - KFF spells out state names, including "District of Columbia". Each name is looked up in
      the `us` package for its USPS abbreviation and two-digit FIPS code, and the script stops
      unless all 50 states and DC match exactly once.

    Notes text:
    - KFF's Notes field contains HTML (links, <br> tags, &nbsp;) and line breaks. notes_text
      removes the tags, decodes entities, and collapses whitespace to single spaces; the words
      are otherwise kept as written.
    - notes_mentions_litigation is True when notes_text mentions a court block, injunction,
      stay, lawsuit, litigation, or a law being struck down (LITIGATION_PATTERN). It is a prompt
      for a human to read the note, not a legal judgment: it also fires on older litigation that
      has since been resolved (e.g. Texas).

Input:
    - data/raw/kff/kff_abortion_status_Q43DW-v<version>_<timestamp>.csv (newest), written by
      code/data_collection/download_kff_abortion_status.py.

    Usage (from anywhere):
        uv run python code/cleaning/clean_kff_abortion_status.py

Output:
    - data/processed/kff/kff_state_environments.csv: one row per state and DC (51 rows), sorted
      by state_abbr, with columns:
        - state_name (str): state name as KFF and the Census spell it.
        - state_abbr (str): two-letter USPS abbreviation (e.g. "TX").
        - state_fips (str): two-digit state FIPS code (e.g. "48"); read it as text.
        - kff_status (str): KFF's category, verbatim.
        - environment (str): ban, restricted, supportive, or excluded (see Notes).
        - notes_text (str): KFF's note, as plain text.
        - notes_mentions_litigation (bool): see Notes.
        - kff_file (str): name of the raw KFF file the row came from.
    - results/reports/clean_kff_abortion_status_report.txt: states in each category and
      environment, and the notes of every state flagged by notes_mentions_litigation.

Author: Matthew DeVerna
"""

import html
import os
import re
from pathlib import Path

import pandas as pd
import us

from toolkit.utils import latest_download

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Paths
KFF_DIR = Path("../../data/raw/kff")
# The chart version the download script pins (CHART_VERSION there); update both together.
KFF_STEM = "kff_abortion_status_Q43DW-v165"
KFF_SUFFIX = ".csv"
OUTPUT_PATH = Path("../../data/processed/kff/kff_state_environments.csv")
REPORT_PATH = Path("../../results/reports/clean_kff_abortion_status_report.txt")

# KFF category -> legal environment of the matched sample (see Notes).
KFF_STATUS_TO_ENVIRONMENT = {
    "Abortion banned": "ban",
    "Gestational limit between 6 and 12 weeks LMP": "restricted",
    "Gestational limit between 18 and 22 weeks LMP": "excluded",
    "Gestational limit at or near viability": "supportive",
    "No gestational limits": "supportive",
}
ENVIRONMENT_ORDER = ["ban", "restricted", "supportive", "excluded"]
N_STATES_AND_DC = 51

# Words in a note that call for a human to read it (see Notes).
LITIGATION_PATTERN = re.compile(
    r"block|injunction|enjoin|\bstay\b|lawsuit|litigation|struck down", re.IGNORECASE
)
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")

OUTPUT_COLUMNS = [
    "state_name",
    "state_abbr",
    "state_fips",
    "kff_status",
    "environment",
    "notes_text",
    "notes_mentions_litigation",
    "kff_file",
]


def notes_to_text(notes):
    """
    Return a KFF note as plain text.

    Parameters
    ----------
    notes : str or float
        The raw Notes field, which may contain HTML; NaN when empty.

    Returns
    -------
    str
        The note without tags or entities, with whitespace collapsed; "" if empty.
    """
    if pd.isna(notes):
        return ""
    text = HTML_TAG_PATTERN.sub(" ", notes)
    text = html.unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def lookup_state(name):
    """
    Return the USPS abbreviation and FIPS code of a state name.

    Parameters
    ----------
    name : str
        State name as KFF spells it, e.g. "District of Columbia".

    Returns
    -------
    tuple of str
        (abbreviation, two-digit FIPS code).

    Raises
    ------
    ValueError
        If the `us` package does not know the name exactly.
    """
    state = us.states.lookup(name)
    if state is None or state.name != name:
        raise ValueError(f"KFF state {name!r} matched {state} in the `us` package")
    return state.abbr, state.fips


def clean_kff(kff_path):
    """
    Return one cleaned row per state from the raw KFF file.

    Parameters
    ----------
    kff_path : pathlib.Path
        The raw KFF CSV.

    Returns
    -------
    pandas.DataFrame
        Columns OUTPUT_COLUMNS, sorted by state_abbr.

    Raises
    ------
    ValueError
        If the file does not have one row for each of the 50 states and DC, or uses a KFF
        category this script does not know.
    """
    # Notes contain line breaks inside quoted fields, so read as real CSV.
    raw = pd.read_csv(kff_path, dtype=str, encoding="utf-8")
    raw.columns = raw.columns.str.strip()
    for column in ["State", "Status of Abortion"]:
        raw[column] = raw[column].str.strip()

    unknown = set(raw["Status of Abortion"]) - set(KFF_STATUS_TO_ENVIRONMENT)
    if unknown:
        raise ValueError(
            f"Unknown KFF categories; add them to the mapping: {sorted(unknown)}"
        )

    abbrs, fips = zip(*raw["State"].map(lookup_state))
    kff = pd.DataFrame(
        {
            "state_name": raw["State"],
            "state_abbr": abbrs,
            "state_fips": fips,
            "kff_status": raw["Status of Abortion"],
            "environment": raw["Status of Abortion"].map(KFF_STATUS_TO_ENVIRONMENT),
            "notes_text": raw["Notes"].map(notes_to_text),
        }
    )
    kff["notes_mentions_litigation"] = kff["notes_text"].str.contains(
        LITIGATION_PATTERN
    )
    kff["kff_file"] = kff_path.name

    expected = {s.abbr for s in us.states.STATES} | {"DC"}
    if len(kff) != N_STATES_AND_DC or set(kff["state_abbr"]) != expected:
        raise ValueError(
            f"Expected one row for each of the 50 states and DC; got {len(kff)} rows, "
            f"missing {sorted(expected - set(kff['state_abbr']))}"
        )
    return kff.sort_values("state_abbr").reset_index(drop=True)[OUTPUT_COLUMNS]


def write_report(kff, kff_path):
    """
    Write the states in each category and environment, and the flagged notes.

    Parameters
    ----------
    kff : pandas.DataFrame
        Output of clean_kff().
    kff_path : pathlib.Path
        The raw KFF file used.
    """
    lines = [
        "clean_kff_abortion_status.py report",
        "",
        f"KFF file: {kff_path.name}",
        f"States and DC: {len(kff)}",
        "",
        "States by legal environment:",
    ]
    for environment in ENVIRONMENT_ORDER:
        group = kff[kff["environment"] == environment]
        lines.append(
            f"  {environment} ({len(group)}): {', '.join(group['state_abbr'])}"
        )
    lines += ["", "States by KFF category:"]
    for status, environment in KFF_STATUS_TO_ENVIRONMENT.items():
        group = kff[kff["kff_status"] == status]
        lines.append(
            f"  {status} -> {environment} ({len(group)}): {', '.join(group['state_abbr'])}"
        )
    flagged = kff[kff["notes_mentions_litigation"]]
    lines += [
        "",
        f"Notes that mention a court block, injunction, stay, lawsuit, or litigation "
        f"({len(flagged)} states; read them, the flag is not a legal judgment):",
    ]
    for row in flagged.itertuples():
        lines += [
            "",
            f"  {row.state_name} [{row.environment}; {row.kff_status}]",
            f"    {row.notes_text}",
        ]
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    """
    Clean the newest KFF file and write the CSV and report.
    """
    kff_path = latest_download(KFF_DIR, KFF_STEM, KFF_SUFFIX)
    print(f"Reading {kff_path}")
    kff = clean_kff(kff_path)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    kff.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")
    write_report(kff, kff_path)
    counts = kff["environment"].value_counts().reindex(ENVIRONMENT_ORDER)
    print(f"Wrote {len(kff)} states to {OUTPUT_PATH}: {counts.to_dict()}")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
