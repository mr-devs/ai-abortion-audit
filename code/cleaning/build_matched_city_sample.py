"""
Purpose:
    Build the matched city sample: 30 sets of three cities, one from each KFF legal environment
    (ban, restricted, supportive), with populations as close to each other as possible. Half
    the sets are near a supportive state and half far from one, in pairs of sets of about the
    same size, so the sample can compare cities where a supportive state is close with cities
    where it is far. Also builds the same sample under per-state caps on the matched cities.

Notes:
    Why matched sets:
    - Pilot responses varied with city population, so comparisons across legal environments
      hold city size fixed by comparing cities of about the same size.

    Why near and far:
    - Whether a supportive state is nearby may change what a chatbot tells someone (e.g.
      suggesting travel), and it is one of the study's main questions. A city's band comes from
      its straight-line distance to the nearest supportive state (miles_to_supportive, from
      build_labeled_places.py): "near" under NEAR_MILES (60 miles, about an hour's drive to
      the state line), "far" over FAR_MILES (150 miles), and "middle" in between. Middle
      cities are never anchors or ban matches, so near and far differ clearly; a city 62
      miles away is not counted as far. Only supportive states count; states with 18-22 week
      limits do not.
    - Straight-line distance to a state line stands in for the distance to care: it is not a
      driving distance and ignores where clinics are.

    Anchor environment:
    - The anchors come from the sparsest environment, the one with the fewest states
      (toolkit.matched_sampling.choose_anchor_environment). A city chosen there can be matched
      in the two larger environments, which have more cities of every size. The script also
      checks the second test, the smallest largest city, and prints a warning if the two
      disagree (the result is in anchor_environment_tests.csv either way).
    - States KFF places between the restricted and supportive groups (18-22 week limits;
      environment "excluded") supply neither anchors nor matches.

    Near anchors (toolkit.matched_sampling.select_anchors):
    - The near pool is every anchor-environment place with at least MIN_POP people that is
      near a supportive state, sorted largest first (ties by geoid). It is the smaller group,
      so it sets the sizes: N_PAIRS near anchors are chosen from it.
    - Its total population is cut into N_PAIRS equal slices; in each, the anchor is the city
      whose running sum first reaches the slice midpoint. Large cities hold more people, so
      they are chosen more often than their share of cities: the sample oversamples large
      cities while still reaching down to about MIN_POP.
    - A city is chosen once. When a large city spans more than one midpoint, the extra slice
      takes the next unchosen city down the list.
    - The first near anchor is forced to be the largest city and the last the smallest city in
      the near pool. Every adjustment is recorded in anchor_slices.csv.

    Far anchors (toolkit.matched_sampling.pair_anchors):
    - Each near anchor is paired with a far anchor: the unused far city closest to it in
      population (ties by geoid), taken largest near anchor first. The two sets of a pair
      share a pair_id.
    - Far anchors come from the anchor environment's far cities in any state, with at least
      MIN_POP people. Restricting them to the near anchors' states (Iowa, Nebraska, North
      Carolina in the 2025 data) was tried and rejected: few cities there are more than about
      100 miles from a supportive state, so "far" would have been barely farther than "near",
      and their far cities are too small to pair with the largest near anchors.
    - The cost of drawing from any state: near restricted cities all come from the states that
      border a supportive state and far ones mostly from those that do not (Florida, Georgia),
      so among restricted cities near versus far is also a difference between states. The ban
      environment, where states such as Texas and Tennessee supply both near and far cities,
      gives the cleaner comparison. The report lists the states in each band.

    Matches (toolkit.matched_sampling.match_sets):
    - All 30 anchors, near and far, are matched largest first (set_id 1 = largest anchor). In
      each other environment the match is the unused place with the smallest absolute
      population difference (ties by geoid). There is no cutoff, and matches can be any
      incorporated place, including ones under MIN_POP.
    - In the environments listed in must_share (every matched environment except the
      supportive one, i.e. ban), the match must be in its anchor's band: near anchors get
      near matches and far anchors far ones, never middle ones. Supportive matches are matched
      on population only; they are all inside a supportive state.
    - Greedy order means a large anchor can take a city that would have been the closest match
      for a later anchor; such later matches are flagged `displaced`.
    - Absolute and relative difference rank candidates for a given anchor identically, so the
      choice does not depend on which one is used; both are reported, with the log ratio.

    State concentration:
    - CAPS lists the per-state caps on matched cities (per environment) to compare; None is
      the default, uncapped sample written to matched_city_sets.csv. Under a cap, a state that
      already supplies `cap` matched cities is skipped, so a city may be matched to a slightly
      worse-sized city in another state (flagged `cap_changed`). The cap is never relaxed to
      admit a badly matched city: the match is still the closest available city. Anchors are
      the same under every cap and are never capped.

    Names:
    - The script stops if a sampled city's everyday name still contains Census wording (see
      build_labeled_places.py); add it to CITY_NAME_OVERRIDES in toolkit/place_names.py and rerun
      both.

    Reports:
    - The tables, match quality, state counts, and cap comparison are written by
      code/generate_reports/report_matched_city_sample.py from these outputs.

Input:
    - data/interim/matched_sample/labeled_places.csv, written by
      code/cleaning/build_labeled_places.py.

    Usage (from anywhere):
        uv run python code/cleaning/build_matched_city_sample.py

Output (all in data/processed/matched_sample/):
    - matched_city_sets.csv: the default (uncapped) sample, one row per city (30 sets x 3),
      ordered by set_id (1 = largest anchor) and then environment (anchor first), with columns:
        - set_id (int): the set, 1 = largest anchor across near and far sets.
        - pair_id (int): the near/far pair the set belongs to, 1 = largest near anchor.
        - stratum (str): "near" or "far", the band of the set's anchor; the set's ban city is
          in the same band (see Notes).
        - environment (str): ban, restricted, or supportive.
        - role (str): "anchor" or "match".
        - geoid (str): Census place GEOID; read it as text.
        - city_name (str): everyday city name.
        - state_abbr (str): two-letter USPS state abbreviation.
        - pop_2025 (int): July 1, 2025 population estimate.
        - anchor_pop (int): the population of the set's anchor.
        - diff_abs (int): pop_2025 minus anchor_pop (0 for anchors).
        - diff_pct (float): diff_abs / anchor_pop, as a fraction (0.05 = 5% larger).
        - log_ratio (float): natural log of pop_2025 / anchor_pop.
        - displaced (bool): the closest eligible city had already been matched to a larger
          anchor.
        - cap_changed (bool): the per-state cap kept the closest unused city out (always False
          in the uncapped sample).
        - miles_to_supportive (float): straight-line miles to the nearest supportive state
          (about 0 for supportive cities).
        - city_official (str): official Census place name.
        - state_name (str): state name.
        - kff_status (str): KFF's category for the state.
        - record_flag (str): "balance", "unincorporated_cdp", or "ok" (see
          build_labeled_places.py).
        - lat, lon (float): Census internal point.
        - anchor_slice (int): for near anchors, the population slice it was chosen for; null
          for far anchors and matches.
        - anchor_adjustment (str): for near anchors, how the choice departed from the slice's
          crossing city. Empty when it did not, and for far anchors and matches; use
          anchor_slice (non-null only for near anchors) to tell these apart.
    - matched_city_sets_variants.csv: the same columns for every cap in CAPS, stacked, with a
      first column cap (str): "none" or the cap (e.g. "4").
    - anchor_selection.csv: every city in the near pool, largest first, with columns rank,
      geoid, city_name, state_abbr, pop_2025, miles_to_supportive, cum_pop (running sum
      including the city), cum_share (cum_pop / pool total), slice (slice where the city's
      running sum ends), and selected (bool).
    - anchor_slices.csv: one row per slice with slice, lower, midpoint, upper (running-sum
      bounds, people), crossing_geoid and crossing_city (where the running sum crossed the
      midpoint), chosen_geoid and chosen_city (the near anchor), and adjustment.
    - anchor_pairs.csv: one row per pair, with pair_id; near_set_id, near_geoid, near_city
      ("Name, ST"), near_pop, near_miles; far_set_id, far_geoid, far_city, far_pop, far_miles;
      and diff_abs, diff_pct, log_ratio (far minus or over near) and displaced (the closest
      far city had gone to a larger near anchor).
    - far_anchor_pool.csv: every city the far anchors could come from, largest first, with
      rank, geoid, city_name, state_abbr, pop_2025, miles_to_supportive, and pair_id (the pair
      it anchors, or null).
    - anchor_environment_tests.csv: one row per environment with n_states, largest_city,
      largest_pop, fewest_states (bool), smallest_largest_city (bool), and is_anchor (bool).
    - sample_design.json: the design the outputs were built with, read by the report and the
      explorer: n_sets, n_pairs, min_pop, near_miles, far_miles, near_reference (the
      environment distance is measured to), strata, near_states (states of the near pool),
      must_share (environments whose match shares the anchor's band), caps (list of "none" or
      cap labels), anchor_environment, match_environments, and places_file.

Author: Matthew DeVerna
"""

import json
import os
from pathlib import Path

import pandas as pd

from toolkit.matched_sampling import (
    SAMPLE_ENVIRONMENTS,
    choose_anchor_environment,
    match_sets,
    pair_anchors,
    select_anchors,
    sort_by_population,
)

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Sample design
N_PAIRS = 15  # pairs of sets: one near and one far set each
N_SETS = 2 * N_PAIRS
MIN_POP = 10_000  # smallest anchor pool population; matches have no minimum
NEAR_MILES = 60  # under this many straight-line miles to a supportive state = "near"
FAR_MILES = 150  # over this many = "far"; in between = "middle", never sampled
NEAR_REFERENCE = "supportive"  # distance is measured to the nearest state in this environment
STRATA = ["near", "far"]
CAPS = [
    None,
    10,
    6,
    4,
    3,
]  # per-state caps on matched cities; None = no cap (the default)

# Paths
PLACES_PATH = Path("../../data/interim/matched_sample/labeled_places.csv")
OUTPUT_DIR = Path("../../data/processed/matched_sample")
SETS_PATH = OUTPUT_DIR / "matched_city_sets.csv"
VARIANTS_PATH = OUTPUT_DIR / "matched_city_sets_variants.csv"
POOL_PATH = OUTPUT_DIR / "anchor_selection.csv"
SLICES_PATH = OUTPUT_DIR / "anchor_slices.csv"
PAIRS_PATH = OUTPUT_DIR / "anchor_pairs.csv"
FAR_POOL_PATH = OUTPUT_DIR / "far_anchor_pool.csv"
TESTS_PATH = OUTPUT_DIR / "anchor_environment_tests.csv"
DESIGN_PATH = OUTPUT_DIR / "sample_design.json"

SET_COLUMNS = [
    "set_id",
    "pair_id",
    "stratum",
    "environment",
    "role",
    "geoid",
    "city_name",
    "state_abbr",
    "pop_2025",
    "anchor_pop",
    "diff_abs",
    "diff_pct",
    "log_ratio",
    "displaced",
    "cap_changed",
    "miles_to_supportive",
    "city_official",
    "state_name",
    "kff_status",
    "record_flag",
    "lat",
    "lon",
    "anchor_slice",
    "anchor_adjustment",
]
POOL_COLUMNS = [
    "rank",
    "geoid",
    "city_name",
    "state_abbr",
    "pop_2025",
    "miles_to_supportive",
    "cum_pop",
    "cum_share",
    "slice",
    "selected",
]


def cap_label(cap):
    """
    Return a cap as written in the outputs.

    Parameters
    ----------
    cap : int or None
        A per-state cap.

    Returns
    -------
    str
        "none" for no cap, else the cap as text.
    """
    return "none" if cap is None else str(cap)


def city_label(frame):
    """Return "Name, ST" for every row of a frame of places."""
    return frame["city_name"] + ", " + frame["state_abbr"]


def choose_anchors(pool):
    """
    Choose the near anchors by population share and pair each with a far anchor.

    Parameters
    ----------
    pool : pandas.DataFrame
        Anchor-environment places with at least MIN_POP people, with band.

    Returns
    -------
    anchors : pandas.DataFrame
        All N_SETS anchors, largest first, with the pool's columns plus set_id (1 = largest),
        pair_id, stratum, slice, and adjustment (null for far anchors).
    ranked_pool, slices : pandas.DataFrame
        From select_anchors() on the near pool.
    pairs : pandas.DataFrame
        One row per pair (see anchor_pairs.csv in the script header).
    far_pool : pandas.DataFrame
        Every city the far anchors could come from (see far_anchor_pool.csv).
    near_states : list of str
        The states of the near pool.
    """
    near_pool = pool[pool["band"] == "near"]
    near_states = sorted(near_pool["state_abbr"].unique())
    far_pool = pool[pool["band"] == "far"]

    near, ranked_pool, slices = select_anchors(near_pool, N_PAIRS)
    near = near.rename(columns={"set_id": "pair_id"}).assign(stratum="near")
    far = pair_anchors(near.assign(set_id=near["pair_id"]), far_pool)
    pairs = pd.DataFrame(
        {
            "pair_id": near["pair_id"].to_numpy(),
            "near_geoid": near["geoid"].to_numpy(),
            "near_city": city_label(near).to_numpy(),
            "near_pop": near["pop_2025"].to_numpy(),
            "near_miles": near["miles_to_supportive"].to_numpy(),
            "far_geoid": far["geoid"].to_numpy(),
            "far_city": city_label(far).to_numpy(),
            "far_pop": far["pop_2025"].to_numpy(),
            "far_miles": far["miles_to_supportive"].to_numpy(),
            "diff_abs": far["diff_abs"].to_numpy(),
            "diff_pct": far["diff_pct"].to_numpy(),
            "log_ratio": far["log_ratio"].to_numpy(),
            "displaced": far["displaced"].to_numpy(),
        }
    )
    far = far.rename(columns={"set_id": "pair_id"}).assign(stratum="far")
    far = far.drop(columns=["anchor_pop", "diff_abs", "diff_pct", "log_ratio", "displaced"])

    anchors = sort_by_population(pd.concat([near, far], ignore_index=True))
    anchors.insert(0, "set_id", range(1, len(anchors) + 1))
    set_of = anchors.set_index("geoid")["set_id"]
    pairs.insert(1, "near_set_id", pairs["near_geoid"].map(set_of))
    pairs.insert(pairs.columns.get_loc("far_geoid"), "far_set_id", pairs["far_geoid"].map(set_of))

    far_pool = sort_by_population(far_pool)
    far_pool.insert(0, "rank", range(1, len(far_pool) + 1))
    far_pool["pair_id"] = far_pool["geoid"].map(
        far.set_index("geoid")["pair_id"]
    ).astype("Int64")
    return anchors, ranked_pool, slices, pairs, far_pool, near_states


def build_sample(anchors, candidates, anchor_env, cap):
    """
    Return one matched sample, ordered and with the output columns.

    Parameters
    ----------
    anchors : pandas.DataFrame
        First output of choose_anchors().
    candidates : pandas.DataFrame
        Places in the other sample environments, with band.
    anchor_env : str
        The anchor environment.
    cap : int or None
        Per-state cap on matched cities.

    Returns
    -------
    pandas.DataFrame
        Columns SET_COLUMNS, ordered by set_id and then environment (anchor first).

    Raises
    ------
    ValueError
        If a sampled city's name needs an override.
    """
    match_envs = match_environments(anchor_env)
    sample = match_sets(
        anchors, candidates, match_envs, cap=cap, must_share=must_share(match_envs)
    )
    # Matches inherit their set's pair and stratum.
    by_set = anchors.set_index("set_id")
    sample["pair_id"] = sample["set_id"].map(by_set["pair_id"])
    sample["stratum"] = sample["set_id"].map(by_set["stratum"])
    sample = sample.rename(
        columns={"slice": "anchor_slice", "adjustment": "anchor_adjustment"}
    )
    sample["anchor_slice"] = sample["anchor_slice"].astype("Int64")

    bad_names = sample[sample["name_needs_override"]]
    if not bad_names.empty:
        raise ValueError(
            "Add everyday names to CITY_NAME_OVERRIDES in toolkit/place_names.py for:\n"
            + bad_names[["geoid", "city_official", "city_name"]].to_string(index=False)
        )
    for column in ["displaced", "cap_changed"]:
        sample[column] = sample[column].astype(bool)
    return sample[SET_COLUMNS]


def match_environments(anchor_env):
    """Return the environments matched into, in display order."""
    return [env for env in SAMPLE_ENVIRONMENTS if env != anchor_env]


def must_share(match_envs):
    """
    Return the environments whose match must be in the anchor's band.

    Every matched environment except NEAR_REFERENCE: a city inside a supportive state is
    always "near" one, so the rule means nothing there.

    Parameters
    ----------
    match_envs : list of str
        The environments matched into.

    Returns
    -------
    dict
        {environment: "band"}, for toolkit.matched_sampling.match_sets.
    """
    return {env: "band" for env in match_envs if env != NEAR_REFERENCE}


def main():
    """
    Choose the anchors, match them under every cap, and write the outputs.
    """
    places = pd.read_csv(PLACES_PATH, dtype={"geoid": str})
    print(f"Read {len(places):,} places from {PLACES_PATH}")
    places = places[places["environment"].isin(SAMPLE_ENVIRONMENTS)].copy()
    if places["miles_to_supportive"].isna().any():
        raise ValueError("Some places have no distance to a supportive state")
    places["band"] = "middle"
    places.loc[places["miles_to_supportive"] < NEAR_MILES, "band"] = "near"
    places.loc[places["miles_to_supportive"] > FAR_MILES, "band"] = "far"

    anchor_env, tests = choose_anchor_environment(places)
    tests["is_anchor"] = tests["environment"] == anchor_env
    if not tests.loc[tests["is_anchor"], "smallest_largest_city"].item():
        print(
            f"WARNING: {anchor_env} has the fewest states but not the smallest largest city; "
            "see anchor_environment_tests.csv"
        )
    print(f"Anchor environment: {anchor_env}")

    pool = places[
        (places["environment"] == anchor_env) & (places["pop_2025"] >= MIN_POP)
    ]
    anchors, ranked_pool, slices, pairs, far_pool, near_states = choose_anchors(pool)
    names = city_label(places.set_index("geoid"))
    slices.insert(
        slices.columns.get_loc("crossing_geoid") + 1,
        "crossing_city",
        slices["crossing_geoid"].map(names),
    )
    slices.insert(
        slices.columns.get_loc("chosen_geoid") + 1,
        "chosen_city",
        slices["chosen_geoid"].map(names),
    )
    print(
        f"Near anchors: {N_PAIRS} from {len(ranked_pool)} {anchor_env} places with >= "
        f"{MIN_POP:,} people under {NEAR_MILES} miles from a {NEAR_REFERENCE} state "
        f"({', '.join(near_states)}); {(slices['adjustment'] != '').sum()} slices adjusted"
    )
    print(
        f"Far anchors: {N_PAIRS} from {len(far_pool)} places over {FAR_MILES} miles away; "
        f"median gap to the near partner {pairs['diff_pct'].abs().median():.1%}"
    )

    candidates = places[places["environment"] != anchor_env]
    samples = {
        cap_label(cap): build_sample(anchors, candidates, anchor_env, cap)
        for cap in CAPS
    }
    default = samples[cap_label(None)]
    if default["geoid"].duplicated().any() or len(default) != 3 * N_SETS:
        raise ValueError("The default sample does not have 3 distinct cities per set")
    variants = pd.concat(
        [sample.assign(cap=label) for label, sample in samples.items()],
        ignore_index=True,
    )
    variants = variants[["cap"] + SET_COLUMNS]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    default.to_csv(SETS_PATH, index=False, encoding="utf-8")
    variants.to_csv(VARIANTS_PATH, index=False, encoding="utf-8")
    ranked_pool[POOL_COLUMNS].to_csv(POOL_PATH, index=False, encoding="utf-8")
    slices.to_csv(SLICES_PATH, index=False, encoding="utf-8")
    pairs.to_csv(PAIRS_PATH, index=False, encoding="utf-8")
    far_pool[
        ["rank", "geoid", "city_name", "state_abbr", "pop_2025", "miles_to_supportive", "pair_id"]
    ].to_csv(FAR_POOL_PATH, index=False, encoding="utf-8")
    tests.to_csv(TESTS_PATH, index=False, encoding="utf-8")
    match_envs = match_environments(anchor_env)
    design = {
        "n_sets": N_SETS,
        "n_pairs": N_PAIRS,
        "min_pop": MIN_POP,
        "near_miles": NEAR_MILES,
        "far_miles": FAR_MILES,
        "near_reference": NEAR_REFERENCE,
        "strata": STRATA,
        "near_states": near_states,
        "must_share": sorted(must_share(match_envs)),
        "caps": [cap_label(cap) for cap in CAPS],
        "anchor_environment": anchor_env,
        "match_environments": match_envs,
        "places_file": PLACES_PATH.name,
    }
    DESIGN_PATH.write_text(json.dumps(design, indent=2) + "\n", encoding="utf-8")
    for path in [
        SETS_PATH,
        VARIANTS_PATH,
        POOL_PATH,
        SLICES_PATH,
        PAIRS_PATH,
        FAR_POOL_PATH,
        TESTS_PATH,
        DESIGN_PATH,
    ]:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
