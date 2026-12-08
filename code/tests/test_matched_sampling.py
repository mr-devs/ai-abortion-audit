"""
Unit tests for the matched city sample in toolkit.matched_sampling: choosing the anchor
environment, selecting anchors by cumulative share of population (moving down the list when a
large city spans two slices, and forcing the largest and smallest cities), closest-population
matching (no reuse, ties by geoid, the displaced and cap flags, the per-state cap, matches that
must share a trait with their anchor), pairing anchors with partners from a second pool, and the
summaries. Also tests the matched sample's place names (toolkit.place_names),
toolkit.kff_policy.load_kff_environments, and toolkit.border_distance.miles_to_states.

The inputs are small inline examples, so the tests do not depend on the data directory.

Run with: uv run pytest code/tests
"""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import us
from shapely.geometry import box

from toolkit.matched_sampling import (
    choose_anchor_environment,
    match_quality,
    match_sets,
    pair_anchors,
    select_anchors,
    state_concentration,
    wide_sets,
)
from toolkit.border_distance import miles_to_states
from toolkit.kff_policy import load_kff_environments
from toolkit.place_names import clean_city_name, has_leftover_wording


def make_pool(pops, env="restricted", state="FL"):
    """Return a pool of places with the given populations and geoids 0000000, 0000001, ..."""
    return pd.DataFrame(
        {
            "geoid": [f"{i:07d}" for i in range(len(pops))],
            "state_abbr": state,
            "city_name": [f"City{i}" for i in range(len(pops))],
            "pop_2025": pops,
            "environment": env,
        }
    )


# A pool of total 200 split into 4 slices of 50 (midpoints 25, 75, 125, 175). Running sums:
# 100, 140, 160, 175, 185, 193, 197, 199, 200. The 100-person city crosses the first two
# midpoints, so slice 2 moves down to rank 2 and slice 3 (crossing at rank 2) to rank 3; slice
# 4 crosses at rank 4 but is forced to the smallest city (rank 9).
POOL_POPS = [100, 40, 20, 15, 10, 8, 4, 2, 1]


def test_select_anchors_moves_down_and_forces_ends():
    anchors, ranked, slices = select_anchors(make_pool(POOL_POPS), n_sets=4)
    assert anchors["pop_2025"].tolist() == [100, 40, 20, 1]
    assert anchors["set_id"].tolist() == [1, 2, 3, 4]
    assert slices["crossing_geoid"].tolist() == [
        "0000000",
        "0000000",
        "0000001",
        "0000003",
    ]
    assert slices["adjustment"].iloc[0] == ""
    assert "already chosen" in slices["adjustment"].iloc[1]
    assert "already chosen" in slices["adjustment"].iloc[2]
    assert "smallest" in slices["adjustment"].iloc[3]
    assert ranked["selected"].sum() == 4
    assert ranked["cum_pop"].iloc[-1] == 200
    assert ranked["slice"].tolist() == [2, 3, 4, 4, 4, 4, 4, 4, 4]


def test_select_anchors_forces_largest_first():
    # Slice 1's midpoint (total 120 / 4 / 2 = 15) is crossed by rank 2 (running sum 10 + 10),
    # so the largest city is forced in.
    anchors, _, slices = select_anchors(
        make_pool([10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10]), n_sets=4
    )
    assert anchors["geoid"].iloc[0] == "0000000"
    assert "largest" in slices["adjustment"].iloc[0]
    assert anchors["geoid"].iloc[-1] == "0000011"


def test_select_anchors_is_deterministic_and_ties_on_geoid():
    pool = make_pool([50, 30, 30, 30, 20, 10, 5])
    shuffled = pool.sample(frac=1, random_state=1)
    first, _, _ = select_anchors(pool, n_sets=3)
    second, _, _ = select_anchors(shuffled, n_sets=3)
    pd.testing.assert_frame_equal(first, second)
    ranked = select_anchors(pool, n_sets=3)[1]
    tied = ranked[ranked["pop_2025"] == 30]["geoid"].tolist()
    assert tied == sorted(tied)


def test_select_anchors_refuses_small_pool():
    with pytest.raises(ValueError, match="fewer than"):
        select_anchors(make_pool([5, 4]), n_sets=3)


def make_candidates():
    """Return ban cities in TX and OK, and supportive cities in CA."""
    ban = pd.concat(
        [
            make_pool([105, 95, 60, 41], env="ban", state="TX"),
            make_pool([99, 39], env="ban", state="OK").assign(
                geoid=["4000000", "4000001"]
            ),
        ]
    )
    supportive = make_pool([100, 50, 40, 30], env="supportive", state="CA").assign(
        geoid=["0600000", "0600001", "0600002", "0600003"]
    )
    return pd.concat([ban, supportive], ignore_index=True)


def make_anchors(pops):
    anchors = make_pool(pops, env="restricted", state="FL").assign(
        geoid=[f"120000{i}" for i in range(len(pops))]
    )
    return anchors.assign(set_id=range(1, len(pops) + 1))


def test_match_sets_closest_without_reuse():
    sample = match_sets(
        make_anchors([100, 40]), make_candidates(), ["ban", "supportive"]
    )
    matches = sample[sample["role"] == "match"]
    assert not matches["geoid"].duplicated().any()
    # Set 1: ban 99 (OK) is closest to 100; supportive 100 is exact.
    set1 = matches[matches["set_id"] == 1].set_index("environment")
    assert set1.loc["ban", "pop_2025"] == 99
    assert set1.loc["supportive", "pop_2025"] == 100
    assert set1.loc["ban", "diff_abs"] == -1
    assert set1.loc["ban", "diff_pct"] == pytest.approx(-0.01)
    # Set 2: ban 39 (OK) and 41 (TX) tie at 1 away; the lower geoid (TX "0000003") wins.
    set2 = matches[matches["set_id"] == 2].set_index("environment")
    assert set2.loc["ban", "geoid"] == "0000003"
    assert set2.loc["supportive", "pop_2025"] == 40
    assert not matches["displaced"].any()


def test_match_sets_flags_displaced():
    # Both anchors are closest to ban 99; the second takes the next closest.
    sample = match_sets(make_anchors([99, 98]), make_candidates(), ["ban"])
    matches = sample[sample["role"] == "match"].set_index("set_id")
    assert matches.loc[1, "pop_2025"] == 99
    assert matches.loc[2, "pop_2025"] == 95
    assert bool(matches.loc[2, "displaced"])
    assert not bool(matches.loc[1, "displaced"])


def test_match_sets_respects_cap():
    sample = match_sets(make_anchors([104, 96]), make_candidates(), ["ban"], cap=1)
    matches = sample[sample["role"] == "match"]
    assert matches.groupby("state_abbr").size().max() == 1
    # Set 1 takes TX 105; set 2's closest unused city is TX 95, but TX is full, so OK 99.
    set2 = matches.set_index("set_id").loc[2]
    assert set2["state_abbr"] == "OK" and bool(set2["cap_changed"])
    # A third set finds both states full.
    with pytest.raises(ValueError, match="No ban city"):
        match_sets(make_anchors([104, 96, 61]), make_candidates(), ["ban"], cap=1)


def test_match_sets_must_share():
    # Ban 99 (OK) is closest to anchor 100, but the anchor is "far" and only TX cities are.
    candidates = make_candidates()
    candidates["band"] = np.where(candidates["state_abbr"] == "TX", "far", "near")
    anchors = make_anchors([100, 40]).assign(band=["far", "near"])
    sample = match_sets(anchors, candidates, ["ban"], must_share={"ban": "band"})
    matches = sample[sample["role"] == "match"].set_index("set_id")
    assert matches.loc[1, "pop_2025"] == 105
    assert matches.loc[2, "state_abbr"] == "OK" and matches.loc[2, "pop_2025"] == 39
    # The closest eligible city was free, so neither match is displaced.
    assert not matches["displaced"].any()
    # Only two ban cities (OK 99 and 39) are near, so a third near anchor finds none left.
    with pytest.raises(ValueError, match="No ban city"):
        match_sets(
            make_anchors([100, 40, 50, 60]).assign(band=["far", "near", "near", "near"]),
            candidates,
            ["ban"],
            must_share={"ban": "band"},
        )


def test_pair_anchors():
    anchors = make_anchors([100, 98])
    pool = make_pool([97, 60, 101], env="restricted", state="GA").assign(
        geoid=["1300000", "1300001", "1300002"]
    )
    partners = pair_anchors(anchors, pool)
    assert partners["set_id"].tolist() == [1, 2]
    # Anchor 100 takes 101 (1 away); anchor 98 would take 97 anyway.
    assert partners["pop_2025"].tolist() == [101, 97]
    assert partners["diff_abs"].tolist() == [1, -1]
    assert partners["environment"].tolist() == ["restricted", "restricted"]
    assert not partners["displaced"].any()
    # Both anchors closest to 101: the second is displaced to 97.
    partners = pair_anchors(make_anchors([101, 100]), pool)
    assert partners["pop_2025"].tolist() == [101, 97]
    assert partners["displaced"].tolist() == [False, True]


def test_miles_to_states():
    # Two one-degree squares in Kansas; distance is to state "02" only.
    states = gpd.GeoDataFrame(
        {"STATEFP": ["01", "02"]},
        geometry=[box(-101, 38, -100, 39), box(-99, 38, -98, 39)],
        crs="EPSG:4326",
    )
    miles = miles_to_states(
        [38.5, 38.5, np.nan], [-98.5, -100.5, -98.5], states, ["02"]
    )
    assert miles[0] == 0
    # 1.5 degrees of longitude at 38.5 N is about 81 miles.
    assert miles[1] == pytest.approx(81, abs=2)
    assert np.isnan(miles[2])
    with pytest.raises(ValueError, match="None of the requested"):
        miles_to_states([38.5], [-98.5], states, ["99"])


def test_summaries():
    sample = match_sets(
        make_anchors([100, 40]), make_candidates(), ["ban", "supportive"]
    )
    quality = match_quality(sample, by=["environment"]).set_index("environment")
    assert quality.loc["supportive", "n_matches"] == 2
    assert quality.loc["supportive", "max_abs_pct"] == 0
    counts, summary = state_concentration(sample)
    summary = summary.set_index("environment")
    assert summary.loc["restricted", "top_state"] == "FL"
    assert summary.loc["ban", "n_states"] == 2
    assert counts["n_cities"].sum() == 6
    wide = wide_sets(sample, ["restricted", "ban", "supportive"])
    assert wide.loc[0, "supportive_city"] == "City0, CA"
    assert wide.loc[0, "restricted_diff_pct"] == 0


def test_choose_anchor_environment():
    places = pd.concat(
        [
            make_pool([500, 10], env="ban", state="TX"),
            make_pool([400], env="ban", state="OK"),
            make_pool([300, 20], env="restricted", state="FL"),
            make_pool([900], env="supportive", state="CA"),
            make_pool([800], env="supportive", state="NY"),
        ]
    )
    anchor, tests = choose_anchor_environment(places)
    assert anchor == "restricted"
    tests = tests.set_index("environment")
    assert tests.loc["restricted", "fewest_states"]
    assert tests.loc["restricted", "smallest_largest_city"]


def test_has_leftover_wording():
    assert has_leftover_wording("Echols County consolidated government")
    assert has_leftover_wording("")
    assert not has_leftover_wording(clean_city_name("Macon-Bibb County"))


def test_clean_city_name():
    assert clean_city_name("Houston city") == "Houston"
    assert clean_city_name("San Buenaventura (Ventura) city") == "Ventura"
    assert clean_city_name("Nashville-Davidson metropolitan government (balance)") == "Nashville"
    assert clean_city_name("Macon-Bibb County") == "Macon"
    assert clean_city_name("Urban Honolulu CDP") == "Honolulu"


def test_load_kff_environments(tmp_path):
    states = us.states.STATES + [us.states.DC]
    kff = pd.DataFrame(
        {
            "state_name": [s.name for s in states],
            "state_abbr": [s.abbr for s in states],
            "state_fips": [s.fips for s in states],
            "kff_status": "Abortion banned",
            "environment": "ban",
            "notes_text": "",
            "notes_mentions_litigation": False,
        }
    )
    path = tmp_path / "kff.csv"
    kff.to_csv(path, index=False)
    loaded = load_kff_environments(path)
    assert loaded.loc["AL", "state_fips"] == "01"
    assert len(loaded) == 51
    kff.assign(environment="other").to_csv(path, index=False)
    with pytest.raises(ValueError, match="Unknown"):
        load_kff_environments(path)
    kff.iloc[:-1].to_csv(path, index=False)
    with pytest.raises(ValueError, match="one row per state"):
        load_kff_environments(path)
