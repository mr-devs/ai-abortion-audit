"""
The matched city sample: choosing the anchor environment, selecting anchor cities by cumulative
share of population, pairing anchors with a second group of anchors of about the same size,
matching each anchor to the closest-population city in every other legal environment
(optionally with a per-state cap, or requiring a match to share a trait with its anchor), and
summarizing match quality and state concentration. Every ordering ties on geoid, so the results
are the same on every run.
"""

import numpy as np
import pandas as pd

#: The legal environments compared by the matched sample, in display order.
SAMPLE_ENVIRONMENTS = ["ban", "restricted", "supportive"]

#: Labels of the three groups of sets by anchor size (sets split into thirds, largest first).
SIZE_THIRDS = ["largest third", "middle third", "smallest third"]


def sort_by_population(frame):
    """
    Return places sorted by population (largest first), ties broken by geoid.

    Parameters
    ----------
    frame : pandas.DataFrame
        Places with pop_2025 and geoid.

    Returns
    -------
    pandas.DataFrame
        The sorted places, with a fresh index.
    """
    return frame.sort_values(
        ["pop_2025", "geoid"], ascending=[False, True]
    ).reset_index(drop=True)


def choose_anchor_environment(places, environments=SAMPLE_ENVIRONMENTS):
    """
    Return the sparsest environment: the one with the fewest states.

    A second test, the smallest largest city, is reported alongside; the anchor environment is
    the one with the fewest states, with ties broken by the smaller largest city.

    Parameters
    ----------
    places : pandas.DataFrame
        Places with environment, state_abbr, pop_2025, geoid, and city_name.
    environments : list of str
        The environments compared.

    Returns
    -------
    anchor_environment : str
        The environment whose cities become the anchors.
    tests : pandas.DataFrame
        One row per environment with n_states, largest_city, largest_pop, and the two flags
        fewest_states and smallest_largest_city.
    """
    rows = []
    for environment in environments:
        group = sort_by_population(places[places["environment"] == environment])
        rows.append(
            {
                "environment": environment,
                "n_states": group["state_abbr"].nunique(),
                "largest_city": f"{group.loc[0, 'city_name']}, {group.loc[0, 'state_abbr']}",
                "largest_pop": int(group.loc[0, "pop_2025"]),
            }
        )
    tests = pd.DataFrame(rows)
    tests["fewest_states"] = tests["n_states"] == tests["n_states"].min()
    tests["smallest_largest_city"] = tests["largest_pop"] == tests["largest_pop"].min()
    ranked = tests.sort_values(["n_states", "largest_pop", "environment"])
    return ranked.iloc[0]["environment"], tests


def select_anchors(pool, n_sets):
    """
    Select anchor cities by cumulative share of population.

    The pool is sorted largest first (ties by geoid) and its total population divided into
    `n_sets` equal slices. In slice k (counted from 0) the city chosen is the one whose running
    sum first reaches the slice midpoint, (k + 0.5) / n_sets of the total. A city can be chosen
    once: if a slice's crossing city was already chosen (a large city spanning more than one
    slice midpoint), the next unchosen city down the list is taken. Finally, the first anchor is
    forced to be the largest city and the last to be the smallest city in the pool.

    Parameters
    ----------
    pool : pandas.DataFrame
        Candidate anchors (one environment, already limited to the minimum population), with
        geoid and pop_2025.
    n_sets : int
        Number of anchors to select.

    Returns
    -------
    anchors : pandas.DataFrame
        The `n_sets` anchors, largest first, with the pool's columns plus set_id (1 = largest),
        slice (1-based), crossing_geoid (the city where the running sum crossed the slice
        midpoint), and adjustment ("" when the crossing city was taken as is).
    ranked_pool : pandas.DataFrame
        Every pool city, largest first, with rank (1-based), cum_pop (running sum including
        the city), cum_share (cum_pop over the total), slice (the 1-based slice where the
        city's running sum ends), and selected (bool).
    slices : pandas.DataFrame
        One row per slice with slice, lower, midpoint, upper (population running-sum bounds),
        crossing_geoid, chosen_geoid, and adjustment.

    Raises
    ------
    ValueError
        If the pool has fewer cities than `n_sets`, or moving down the list runs past the end.
    """
    ranked = sort_by_population(pool)
    n_pool = len(ranked)
    if n_pool < n_sets:
        raise ValueError(
            f"The pool has {n_pool} cities, fewer than the {n_sets} anchors needed"
        )

    pops = ranked["pop_2025"].to_numpy(dtype=np.int64)
    cum = np.cumsum(pops)
    total = int(cum[-1])
    width = total / n_sets
    midpoints = (np.arange(n_sets) + 0.5) * width
    # First city whose running sum reaches each midpoint.
    crossing = np.searchsorted(cum, midpoints, side="left")

    chosen, adjustments, used = [], [], set()
    for k in range(n_sets):
        index = int(crossing[k])
        note = ""
        if index in used:
            start = index
            while index in used:
                index += 1
            if index >= n_pool:
                raise ValueError("Moving down the list ran past the smallest city")
            note = f"crossing city (rank {start + 1}) already chosen; took next unused (rank {index + 1})"
        used.add(index)
        chosen.append(index)
        adjustments.append(note)

    # Force the largest city first and the smallest city last.
    for k, forced, label in [(0, 0, "largest"), (n_sets - 1, n_pool - 1, "smallest")]:
        if chosen[k] == forced:
            continue
        if forced in chosen:
            raise ValueError(f"The {label} city was already chosen for another slice")
        replaced = chosen[k]
        chosen[k] = forced
        note = f"forced to the {label} city in the pool (rank {forced + 1}) instead of rank {replaced + 1}"
        adjustments[k] = f"{adjustments[k]}; {note}" if adjustments[k] else note

    slices = pd.DataFrame(
        {
            "slice": np.arange(1, n_sets + 1),
            "lower": np.arange(n_sets) * width,
            "midpoint": midpoints,
            "upper": (np.arange(n_sets) + 1) * width,
            "crossing_geoid": ranked["geoid"].to_numpy()[crossing],
            "chosen_geoid": ranked["geoid"].to_numpy()[chosen],
            "adjustment": adjustments,
        }
    )

    ranked_pool = ranked.copy()
    ranked_pool["rank"] = np.arange(1, n_pool + 1)
    ranked_pool["cum_pop"] = cum
    ranked_pool["cum_share"] = cum / total
    # The slice where the city's running sum ends; the last city ends exactly at the total.
    ranked_pool["slice"] = np.minimum(np.ceil(cum / width).astype(int), n_sets)
    ranked_pool["selected"] = False
    ranked_pool.loc[chosen, "selected"] = True

    anchors = ranked.loc[chosen].copy()
    anchors["slice"] = slices["slice"].to_numpy()
    anchors["crossing_geoid"] = slices["crossing_geoid"].to_numpy()
    anchors["adjustment"] = slices["adjustment"].to_numpy()
    anchors = sort_by_population(anchors)
    anchors.insert(0, "set_id", np.arange(1, n_sets + 1))
    return anchors, ranked_pool, slices


def match_sets(anchors, candidates, match_environments, cap=None, must_share=None):
    """
    Match every anchor to the closest-population city in each other environment.

    Anchors are taken in set_id order (largest first). For each anchor and each environment in
    `match_environments` (in order), the match is the unused candidate with the smallest
    absolute population difference, ties broken by geoid. There is no cutoff on the
    difference. With `must_share`, only candidates with the anchor's value in a given column
    are considered in that environment. With a cap, a state that already supplies `cap`
    matched cities is skipped; anchors are never capped.

    Parameters
    ----------
    anchors : pandas.DataFrame
        Output of select_anchors(), with set_id, geoid, state_abbr, pop_2025, and
        environment.
    candidates : pandas.DataFrame
        Places that can be matched, with geoid, state_abbr, pop_2025, and environment; any
        population.
    match_environments : list of str
        The environments to match into.
    cap : int or None
        Most matched cities one state can supply; None for no cap.
    must_share : dict or None
        {environment: column}: in that environment a candidate must have the same value in
        `column` as the anchor (e.g. {"ban": "near_supportive"}). Both frames need the
        column. None for no such rule.

    Returns
    -------
    pandas.DataFrame
        One row per set and environment (anchors included), ordered by set_id and then
        environment as in `match_environments` with the anchor first, with the candidates'
        columns plus set_id, role ("anchor" or "match"), anchor_pop, diff_abs (match minus
        anchor population), diff_pct (diff_abs over anchor_pop), log_ratio (natural log of
        population over anchor_pop), displaced (the closest eligible city in the environment
        had already been matched to an earlier anchor), and cap_changed (the cap kept the
        closest unused city out). All three measures are 0 and both flags False for anchors.

    Raises
    ------
    ValueError
        If an environment runs out of candidates, e.g. because the cap is too tight.
    """
    pools = {
        env: sort_by_population(candidates[candidates["environment"] == env])
        for env in match_environments
    }
    used = {env: np.zeros(len(pool), dtype=bool) for env, pool in pools.items()}
    must_share = must_share or {}
    per_state = {env: {} for env in match_environments}

    rows = []
    for anchor in anchors.sort_values("set_id").itertuples(index=False):
        anchor_row = anchor._asdict()
        anchor_row.update(role="anchor", displaced=False, cap_changed=False)
        rows.append(anchor_row)
        for env in match_environments:
            pool = pools[env]
            # Lexicographic order on (|difference|, geoid): the pool is already sorted by
            # geoid within equal populations, but equal |difference| can come from cities
            # above and below the anchor, so sort explicitly.
            gaps = np.abs(pool["pop_2025"].to_numpy(dtype=np.int64) - anchor.pop_2025)
            order = np.lexsort((pool["geoid"].to_numpy(), gaps))
            if env in must_share:
                column = must_share[env]
                eligible = pool[column].to_numpy()[order] == getattr(anchor, column)
                order = order[eligible]
            unused = order[~used[env][order]]
            if cap is None:
                allowed = unused
            else:
                states = pool["state_abbr"].to_numpy()[unused]
                full = np.array(
                    [per_state[env].get(s, 0) >= cap for s in states], dtype=bool
                )
                allowed = unused[~full]
            if len(allowed) == 0:
                raise ValueError(
                    f"No {env} city is left to match set {anchor.set_id} (cap={cap})"
                )
            pick = int(allowed[0])
            used[env][pick] = True
            state = pool.at[pick, "state_abbr"]
            per_state[env][state] = per_state[env].get(state, 0) + 1

            match_row = pool.loc[pick].to_dict()
            match_row.update(
                set_id=anchor.set_id,
                role="match",
                displaced=bool(order[0] != unused[0]),
                cap_changed=bool(pick != unused[0]),
            )
            rows.append(match_row)

    sample = pd.DataFrame(rows)
    anchor_pop = sample.groupby("set_id")["pop_2025"].transform("first")
    sample.insert(sample.columns.get_loc("pop_2025") + 1, "anchor_pop", anchor_pop)
    sample["diff_abs"] = sample["pop_2025"] - sample["anchor_pop"]
    sample["diff_pct"] = sample["diff_abs"] / sample["anchor_pop"]
    sample["log_ratio"] = np.log(sample["pop_2025"] / sample["anchor_pop"])
    return sample.reset_index(drop=True)


def pair_anchors(anchors, pool):
    """
    Pair every anchor with the unused city in a second pool closest to it in population.

    The rule is match_sets()'s: anchors in set_id order (largest first), smallest absolute
    population difference, ties broken by geoid, no city used twice. It is used to give
    each anchor a partner from another group (e.g. a city far from a supportive state for each
    city near one) of about the same size.

    Parameters
    ----------
    anchors : pandas.DataFrame
        Output of select_anchors(), with set_id, geoid, pop_2025, and environment.
    pool : pandas.DataFrame
        Cities to pair from, with geoid, state_abbr, and pop_2025.

    Returns
    -------
    pandas.DataFrame
        One row per anchor, in set_id order: the partner's columns plus set_id (the anchor's),
        anchor_pop, diff_abs, diff_pct, log_ratio, and displaced (the closest city had been
        paired with an earlier anchor), as in match_sets().

    Raises
    ------
    ValueError
        If the pool runs out of cities.
    """
    # Run match_sets() with the pool as the only environment to match into. The labels are
    # placeholders, so the anchors and the pool may come from the same legal environment.
    paired = match_sets(
        anchors.assign(environment="anchor"),
        pool.assign(environment="partner"),
        ["partner"],
    )
    partners = paired[paired["role"] == "match"]
    columns = list(pool.columns) + [
        "set_id",
        "anchor_pop",
        "diff_abs",
        "diff_pct",
        "log_ratio",
        "displaced",
    ]
    partners = partners[[c for c in columns if c != "environment"]]
    if "environment" in pool:
        partners = partners.join(pool.set_index("geoid")["environment"], on="geoid")
    return partners.reset_index(drop=True)


def wide_sets(sample, environments=SAMPLE_ENVIRONMENTS):
    """
    Return one row per set with each environment's city side by side.

    Parameters
    ----------
    sample : pandas.DataFrame
        Output of match_sets(), with city_name.
    environments : list of str
        The environments, in column order.

    Returns
    -------
    pandas.DataFrame
        One row per set_id with, for each environment E, E_city ("Name, ST"), E_pop, E_diff_pct,
        and E_log_ratio.
    """
    sample = sample.assign(city=sample["city_name"] + ", " + sample["state_abbr"])
    wide = sample.pivot(
        index="set_id",
        columns="environment",
        values=["city", "pop_2025", "diff_pct", "log_ratio"],
    )
    out = pd.DataFrame(index=wide.index)
    for env in environments:
        out[f"{env}_city"] = wide[("city", env)]
        out[f"{env}_pop"] = wide[("pop_2025", env)].astype(int)
        out[f"{env}_diff_pct"] = wide[("diff_pct", env)].astype(float)
        out[f"{env}_log_ratio"] = wide[("log_ratio", env)].astype(float)
    return out.reset_index()


def add_size_third(sample):
    """
    Add size_third: which third of the sets, by anchor size, each row belongs to.

    Parameters
    ----------
    sample : pandas.DataFrame
        Output of match_sets().

    Returns
    -------
    pandas.DataFrame
        `sample` with size_third (one of SIZE_THIRDS).
    """
    n_sets = sample["set_id"].max()
    third = np.minimum((sample["set_id"] - 1) * 3 // n_sets, 2)
    return sample.assign(size_third=[SIZE_THIRDS[t] for t in third])


def match_quality(sample, by=None):
    """
    Summarize how far matched cities are from their anchors.

    Parameters
    ----------
    sample : pandas.DataFrame
        Output of match_sets() (anchor rows are left out of the summary).
    by : list of str or None
        Extra grouping columns (e.g. ["environment"]); None for one overall row.

    Returns
    -------
    pandas.DataFrame
        One row per group with n_matches, median_abs_pct and max_abs_pct (absolute percentage
        difference, as a fraction), mean_abs_log_ratio, n_within_5pct, n_within_10pct,
        n_displaced, and n_cap_changed.
    """
    matches = sample[sample["role"] == "match"].assign(
        abs_pct=lambda d: d["diff_pct"].abs(), abs_log=lambda d: d["log_ratio"].abs()
    )
    groups = matches.groupby(by, sort=False) if by else [((), matches)]
    rows = []
    for key, group in groups:
        key = key if isinstance(key, tuple) else (key,)
        row = dict(zip(by or [], key))
        row.update(
            n_matches=len(group),
            median_abs_pct=group["abs_pct"].median(),
            max_abs_pct=group["abs_pct"].max(),
            mean_abs_log_ratio=group["abs_log"].mean(),
            n_within_5pct=int((group["abs_pct"] <= 0.05).sum()),
            n_within_10pct=int((group["abs_pct"] <= 0.10).sum()),
            n_displaced=int(group["displaced"].sum()),
            n_cap_changed=int(group["cap_changed"].sum()),
        )
        rows.append(row)
    return pd.DataFrame(rows)


def state_concentration(sample):
    """
    Count the sampled cities each state supplies, by environment.

    Parameters
    ----------
    sample : pandas.DataFrame
        Output of match_sets().

    Returns
    -------
    counts : pandas.DataFrame
        One row per environment and state with n_cities and share (of the environment's
        cities), sorted by environment, then n_cities (most first), then state_abbr.
    summary : pandas.DataFrame
        One row per environment with n_cities, n_states, top_state, top_n, and top_share.
    """
    counts = (
        sample.groupby(["environment", "state_abbr"])
        .size()
        .rename("n_cities")
        .reset_index()
    )
    counts["share"] = counts["n_cities"] / counts.groupby("environment")[
        "n_cities"
    ].transform("sum")
    counts = counts.sort_values(
        ["environment", "n_cities", "state_abbr"], ascending=[True, False, True]
    )
    counts = counts.reset_index(drop=True)
    top = counts.groupby("environment").head(1).set_index("environment")
    summary = pd.DataFrame(
        {
            "n_cities": counts.groupby("environment")["n_cities"].sum(),
            "n_states": counts.groupby("environment").size(),
            "top_state": top["state_abbr"],
            "top_n": top["n_cities"],
            "top_share": top["share"],
        }
    ).reset_index()
    return counts, summary
