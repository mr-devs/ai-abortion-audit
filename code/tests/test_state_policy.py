"""
Unit tests for toolkit.state_policy: each state's Guttmacher category and the
friendly neighboring states of total-ban states.

The inputs are small files written to a temporary directory, so the tests do
not depend on the data directory.

Run with: uv run pytest code/tests
"""

import pandas as pd
import pytest
import us

from toolkit.state_policy import friendly_neighbors, load_state_policy


@pytest.fixture
def policy(tmp_path):
    """Every state "protective", except a few set by hand."""
    slugs = [s.name.lower().replace(" ", "-") for s in us.states.STATES] + ["dc"]
    table = pd.DataFrame(
        {
            "state_slug": slugs,
            "environment_type": "protective",
            "category_rank": 5,
            "total_ban": False,
        }
    ).set_index("state_slug")
    table.loc["texas", ["environment_type", "category_rank", "total_ban"]] = [
        "most restrictive",
        1,
        True,
    ]
    table.loc["oklahoma", ["environment_type", "category_rank", "total_ban"]] = [
        "most restrictive",
        1,
        True,
    ]
    # Most restrictive, but without a total ban.
    table.loc["louisiana", ["environment_type", "category_rank"]] = ["most restrictive", 1]
    path = tmp_path / "guttmacher.csv"
    table.reset_index().to_csv(path, index=False)
    return load_state_policy(path)


def test_policy_is_indexed_by_abbreviation_and_includes_dc(policy):
    assert len(policy) == 51
    assert policy.loc["TX", "total_ban"]
    assert not policy.loc["DC", "total_ban"]
    assert policy.loc["NM", "environment_type"] == "protective"


def test_missing_state_raises(tmp_path):
    path = tmp_path / "guttmacher.csv"
    pd.DataFrame(
        {
            "state_slug": ["texas"],
            "environment_type": ["most restrictive"],
            "category_rank": [1],
            "total_ban": [True],
        }
    ).to_csv(path, index=False)
    with pytest.raises(ValueError):
        load_state_policy(path)


def test_friendly_neighbors(policy, tmp_path):
    neighbors = pd.DataFrame(
        [
            ("TX", "NM", "land"),
            ("TX", "OK", "land"),  # another ban state: not friendly
            ("TX", "LA", "land"),  # most restrictive without a ban: not friendly
            ("OK", "TX", "land"),
            ("OK", "KS", "land"),
            ("OK", "CO", "point"),  # a point contact does not count
        ],
        columns=["state_abbr", "neighbor_abbr", "border_type"],
    )
    path = tmp_path / "neighbors.csv"
    neighbors.to_csv(path, index=False)
    assert friendly_neighbors(policy, path) == {"OK": ["KS"], "TX": ["NM"]}
