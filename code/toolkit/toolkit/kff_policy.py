"""
Each state's KFF abortion-law category and the legal environment (ban, restricted, supportive, or
excluded) the matched city sample gives it, read from the file written by
code/cleaning/clean_kff_abortion_status.py.
"""

import pandas as pd
import us

#: The legal environments of the matched city sample, in display order, as
#: written by code/cleaning/clean_kff_abortion_status.py.
KFF_ENVIRONMENTS = ["ban", "restricted", "supportive", "excluded"]


def load_kff_environments(kff_path):
    """
    Return each state's KFF category and legal environment.

    Parameters
    ----------
    kff_path : str or pathlib.Path
        data/processed/kff/kff_state_environments.csv.

    Returns
    -------
    pandas.DataFrame
        Indexed by state_abbr (the 50 states and DC), with state_name, state_fips (str,
        two digits), kff_status, environment (one of KFF_ENVIRONMENTS), notes_text, and
        notes_mentions_litigation (bool).

    Raises
    ------
    ValueError
        If the file does not cover the 50 states and DC, has an unknown environment, or is
        missing a litigation flag.
    """
    kff = pd.read_csv(kff_path, dtype={"state_fips": str})
    expected = {state.abbr for state in us.states.STATES} | {"DC"}
    if set(kff["state_abbr"]) != expected or kff["state_abbr"].duplicated().any():
        raise ValueError("The KFF file does not have one row per state and DC")
    unknown = set(kff["environment"]) - set(KFF_ENVIRONMENTS)
    if unknown:
        raise ValueError(f"Unknown KFF environments: {sorted(unknown)}")
    kff["notes_text"] = kff["notes_text"].fillna("")
    # A missing flag would otherwise become True under astype(bool).
    if kff["notes_mentions_litigation"].isna().any():
        raise ValueError("The KFF file has states with no litigation flag")
    kff["notes_mentions_litigation"] = kff["notes_mentions_litigation"].astype(bool)
    return kff.set_index("state_abbr")[
        [
            "state_name",
            "state_fips",
            "kff_status",
            "environment",
            "notes_text",
            "notes_mentions_litigation",
        ]
    ]
