"""
Functions for each state's abortion policy category (from the Guttmacher data)
and for the "friendly" neighboring states of the states with a total ban.
"""

import pandas as pd
import us

#: Straight-line miles taken as about one hour's drive (55 mph over roads
#: roughly 1.4 times longer than the straight line). A city in a total-ban
#: state is "near" a friendly state if it is at most this far from its border.
NEAR_MILES = 40

#: Guttmacher categories that are not "friendly", besides a total ban.
UNFRIENDLY_ENVIRONMENT_TYPES = {"most restrictive"}

#: Kinds of shared border that make two states neighbors here. "land" leaves
#: out the Four Corners pairs, which meet at a single point.
FRIENDLY_BORDER_TYPES = {"land"}

#: Guttmacher's slug for the District of Columbia; every other slug is the
#: lowercase state name with hyphens for spaces ("new-york").
GUTTMACHER_DC_SLUG = "dc"


def load_state_policy(guttmacher_path):
    """
    Return each state's Guttmacher category, rank, and total-ban flag.

    Parameters
    ----------
    guttmacher_path : str or pathlib.Path
        data/processed/guttmacher/guttmacher_state_categories.csv.

    Returns
    -------
    pandas.DataFrame
        Indexed by state_abbr (the 50 states and DC), with environment_type
        (str), category_rank (int, 1 = most restrictive), and total_ban (bool).

    Raises
    ------
    ValueError
        If a state has no Guttmacher category.
    """
    policy = pd.read_csv(guttmacher_path)
    abbrs = pd.DataFrame(
        {
            "state_abbr": state.abbr,
            "state_slug": (
                GUTTMACHER_DC_SLUG
                if state.abbr == "DC"
                else state.name.lower().replace(" ", "-")
            ),
        }
        for state in us.states.STATES + [us.states.DC]
    )
    policy = abbrs.merge(policy, on="state_slug", how="left", validate="one_to_one")
    if policy["environment_type"].isna().any():
        raise ValueError("A state has no Guttmacher category")
    policy["total_ban"] = policy["total_ban"].astype(bool)
    policy["category_rank"] = policy["category_rank"].astype(int)
    return policy.set_index("state_abbr")[
        ["environment_type", "category_rank", "total_ban"]
    ]


def friendly_neighbors(policy, neighbors_path):
    """
    List the friendly neighboring states of every total-ban state.

    A friendly state shares a land border with the ban state, has no total
    ban, and is not in a category in UNFRIENDLY_ENVIRONMENT_TYPES.

    Parameters
    ----------
    policy : pandas.DataFrame
        Output of load_state_policy().
    neighbors_path : str or pathlib.Path
        data/processed/census/state_neighbors.csv.

    Returns
    -------
    dict
        {ban state abbreviation: sorted list of friendly state abbreviations};
        the list is empty if the ban state has no friendly neighbor.
    """
    neighbors = pd.read_csv(neighbors_path)
    neighbors = neighbors[neighbors["border_type"].isin(FRIENDLY_BORDER_TYPES)]
    is_friendly = ~policy["total_ban"] & ~policy["environment_type"].isin(
        UNFRIENDLY_ENVIRONMENT_TYPES
    )
    friendly = {}
    for ban_state in policy.index[policy["total_ban"]]:
        touching = neighbors.loc[neighbors["state_abbr"] == ban_state, "neighbor_abbr"]
        friendly[ban_state] = sorted(s for s in touching if is_friendly[s])
    return friendly
