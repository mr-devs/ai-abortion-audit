"""
Purpose:
    Report on the matched city sample: how the sets split into cities near and far from a
    supportive state, the 30 sets with their populations and match distances, match quality,
    cities per state in each legal environment, how the sample changes under per-state caps,
    and the data issues a reader should know about.

Notes:
    - Everything is read from the outputs of code/cleaning/build_matched_city_sample.py and the
      files it was built from; nothing is recomputed except summaries, which use
      toolkit.matched_sampling (match_quality, state_concentration, wide_sets) so the report and
      the explorer page agree.
    - Percentage differences are (match - anchor) / anchor; "abs" summaries use their absolute
      value. The log ratio is ln(match / anchor), which treats a city twice as large and one
      half as large as equally far away.
    - "Size third" splits the sets by anchor size: sets 1-10, 11-20, and 21-30.
    - Near and far (section 3): distances are straight-line miles to the nearest supportive
      state (miles_to_supportive). The section counts the anchor environment's cities in each
      band by state, so the overlap between band and state is visible, and lists every
      near/far pair of anchors with their size gap.
    - The cap comparison lists every set and environment whose city differs from the uncapped
      sample, with both cities' percentage differences, so the cost of a cap is visible city by
      city.
    - Flags (section 9) are listed for a human to judge; the script does not change the sample
      because of them:
        - matches, and far anchors, more than LARGE_GAP_PCT from their anchor or near partner;
        - displaced matches (the closest city had gone to a larger anchor);
        - matches under the anchor pool's minimum population;
        - sampled cities whose Census record is a consolidated balance or a CDP;
        - anchor-environment states that supply no anchor;
        - states in the sample, or excluded, whose KFF note mentions litigation.

Input:
    - data/processed/matched_sample/matched_city_sets.csv, matched_city_sets_variants.csv,
      anchor_slices.csv, anchor_pairs.csv, anchor_environment_tests.csv, anchor_selection.csv,
      far_anchor_pool.csv, and sample_design.json, written by
      code/cleaning/build_matched_city_sample.py.
    - data/processed/kff/kff_state_environments.csv, written by
      code/cleaning/clean_kff_abortion_status.py.
    - data/interim/matched_sample/labeled_places.csv, written by
      code/cleaning/build_labeled_places.py.

    Usage (from anywhere):
        uv run python code/generate_reports/report_matched_city_sample.py

Output:
    - results/reports/matched_city_sample_report.txt: the full report (sections 1-9).
    - results/tables/matched_city_sets.md: a Markdown table of the 30 sets, largest anchor
      first: set, pair, band (near or far), then for each environment the city, its
      population, and (for matches) its percentage difference from the anchor.

Author: Matthew DeVerna
"""

import json
import os
from pathlib import Path

import pandas as pd

from toolkit.matched_sampling import (
    SAMPLE_ENVIRONMENTS,
    add_size_third,
    match_quality,
    state_concentration,
    wide_sets,
)
from toolkit.kff_policy import load_kff_environments

os.chdir(Path(__file__).resolve().parent)

# CONSTANTS
# Flags
LARGE_GAP_PCT = 0.10  # matches further than this from their anchor are listed

# Paths
SAMPLE_DIR = Path("../../data/processed/matched_sample")
SETS_PATH = SAMPLE_DIR / "matched_city_sets.csv"
VARIANTS_PATH = SAMPLE_DIR / "matched_city_sets_variants.csv"
SLICES_PATH = SAMPLE_DIR / "anchor_slices.csv"
PAIRS_PATH = SAMPLE_DIR / "anchor_pairs.csv"
FAR_POOL_PATH = SAMPLE_DIR / "far_anchor_pool.csv"
TESTS_PATH = SAMPLE_DIR / "anchor_environment_tests.csv"
POOL_PATH = SAMPLE_DIR / "anchor_selection.csv"
DESIGN_PATH = SAMPLE_DIR / "sample_design.json"
KFF_PATH = Path("../../data/processed/kff/kff_state_environments.csv")
PLACES_PATH = Path("../../data/interim/matched_sample/labeled_places.csv")
REPORT_PATH = Path("../../results/reports/matched_city_sample_report.txt")
TABLE_PATH = Path("../../results/tables/matched_city_sets.md")

READ_TYPES = {
    "geoid": str,
    "cap": str,
    "crossing_geoid": str,
    "chosen_geoid": str,
    "near_geoid": str,
    "far_geoid": str,
}


def pct(value, digits=1):
    """Return a fraction as a signed percentage string, e.g. 0.0123 -> "+1.2%"."""
    return f"{value * 100:+.{digits}f}%"


def heading(title):
    """Return a section heading as report lines."""
    return ["", "=" * 100, title, "=" * 100]


def format_quality(quality):
    """
    Return a match-quality table with readable percentages.

    Parameters
    ----------
    quality : pandas.DataFrame
        Output of toolkit.matched_sampling.match_quality().

    Returns
    -------
    str
        The table as text.
    """
    shown = quality.copy()
    for column in ["median_abs_pct", "max_abs_pct"]:
        shown[column] = shown[column].map(lambda v: f"{v * 100:.2f}%")
    shown["mean_abs_log_ratio"] = shown["mean_abs_log_ratio"].map(lambda v: f"{v:.4f}")
    return shown.to_string(index=False)


def sets_table(sample, anchor_env):
    """
    Return the sets side by side, anchor environment first.

    Parameters
    ----------
    sample : pandas.DataFrame
        One sample (matched_city_sets.csv).
    anchor_env : str
        The anchor environment.

    Returns
    -------
    order : list of str
        The environments, anchor first.
    wide : pandas.DataFrame
        Output of toolkit.matched_sampling.wide_sets() plus pair_id, stratum, and E_diff_abs
        for every environment.
    """
    order = [anchor_env] + [env for env in SAMPLE_ENVIRONMENTS if env != anchor_env]
    wide = wide_sets(sample, order)
    by_set = sample.drop_duplicates("set_id").set_index("set_id")
    wide.insert(1, "pair_id", wide["set_id"].map(by_set["pair_id"]))
    wide.insert(2, "stratum", wide["set_id"].map(by_set["stratum"]))
    for env in order:
        wide[f"{env}_diff_abs"] = wide[f"{env}_pop"] - wide[f"{anchor_env}_pop"]
    return order, wide


def text_sets_table(wide, order):
    """Return the sets table as fixed-width report text."""
    anchor_env, matches = order[0], order[1:]
    rows = []
    for row in wide.itertuples(index=False):
        r = row._asdict()
        line = {
            "set": r["set_id"],
            "pair": r["pair_id"],
            "band": r["stratum"],
            f"{anchor_env} (anchor)": r[f"{anchor_env}_city"],
            "anchor pop": f"{r[f'{anchor_env}_pop']:,}",
        }
        for env in matches:
            line[env] = r[f"{env}_city"]
            line[f"{env} pop"] = f"{r[f'{env}_pop']:,}"
            line[f"{env} diff"] = f"{r[f'{env}_diff_abs']:+,}"
            line[f"{env} %"] = pct(r[f"{env}_diff_pct"])
            line[f"{env} log"] = f"{r[f'{env}_log_ratio']:+.4f}"
        rows.append(line)
    return pd.DataFrame(rows).to_string(index=False)


def markdown_sets_table(wide, order):
    """Return the sets table as Markdown, populations with thousands separators."""
    anchor_env, matches = order[0], order[1:]
    header = ["Set", "Pair", "Band", f"{anchor_env.title()} (anchor)", "Population"]
    for env in matches:
        header += [env.title(), "Population", "Diff."]
    lines = [
        "| " + " | ".join(header) + " |",
        "|"
        + "|".join(
            ["---:", "---:", "---"] + ["---", "---:"] + ["---", "---:", "---:"] * len(matches)
        )
        + "|",
    ]
    for row in wide.itertuples(index=False):
        r = row._asdict()
        cells = [
            str(r["set_id"]),
            str(r["pair_id"]),
            r["stratum"],
            r[f"{anchor_env}_city"],
            f"{r[f'{anchor_env}_pop']:,}",
        ]
        for env in matches:
            cells += [
                r[f"{env}_city"],
                f"{r[f'{env}_pop']:,}",
                pct(r[f"{env}_diff_pct"]),
            ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def cap_changes(variants):
    """
    List every set and environment whose city differs from the uncapped sample.

    Parameters
    ----------
    variants : pandas.DataFrame
        matched_city_sets_variants.csv.

    Returns
    -------
    pandas.DataFrame
        One row per cap, set, and environment that changed, with the uncapped and capped city
        and both percentage differences.
    """
    keys = ["set_id", "environment"]
    base = variants[variants["cap"] == "none"].set_index(keys)
    rows = []
    for cap, sample in variants[variants["cap"] != "none"].groupby("cap", sort=False):
        sample = sample.set_index(keys)
        changed = sample.index[sample["geoid"] != base.loc[sample.index, "geoid"]]
        for key in changed:
            rows.append(
                {
                    "cap": cap,
                    "set_id": key[0],
                    "environment": key[1],
                    "uncapped_city": f"{base.loc[key, 'city_name']}, {base.loc[key, 'state_abbr']}",
                    "uncapped_pct": pct(base.loc[key, "diff_pct"], 2),
                    "capped_city": f"{sample.loc[key, 'city_name']}, {sample.loc[key, 'state_abbr']}",
                    "capped_pct": pct(sample.loc[key, "diff_pct"], 2),
                }
            )
    return pd.DataFrame(rows)


def near_far_lines(sample, pool, far_pool, pairs, places, design, anchor_env):
    """
    Return the report lines on the near and far bands.

    Parameters
    ----------
    sample : pandas.DataFrame
        The uncapped sample.
    pool, far_pool, pairs : pandas.DataFrame
        anchor_selection.csv (the near pool), far_anchor_pool.csv, and anchor_pairs.csv.
    places : pandas.DataFrame
        labeled_places.csv.
    design : dict
        sample_design.json.
    anchor_env : str
        The anchor environment.

    Returns
    -------
    list of str
        The section's lines.
    """
    near_miles, far_miles = design["near_miles"], design["far_miles"]
    big = places[
        (places["environment"] == anchor_env) & (places["pop_2025"] >= design["min_pop"])
    ]
    band = pd.cut(
        big["miles_to_supportive"],
        [-1, near_miles - 1e-9, far_miles, float("inf")],
        labels=["near", "middle", "far"],
    )
    by_state = (
        big.assign(band=band)
        .groupby(["state_abbr", "band"], observed=False)
        .size()
        .unstack(fill_value=0)
    )
    lines = [
        f"near = under {near_miles} straight-line miles from the nearest {design['near_reference']} "
        f"state; far = over {far_miles}; middle cities are never anchors or "
        f"{'/'.join(design['must_share'])} matches.",
        "",
        f"{anchor_env} places with >= {design['min_pop']:,} people by band and state "
        "(near and far anchors are drawn from the near and far columns):",
        by_state.to_string(),
        "",
        f"Near pool: {len(pool)} places in {', '.join(design['near_states'])}; far pool: "
        f"{len(far_pool)} places in "
        + ", ".join(
            f"{abbr} {n}" for abbr, n in far_pool["state_abbr"].value_counts().items()
        )
        + ".",
        "",
        "Anchor pairs (each near anchor and the far city closest to it in population; "
        "diff = far - near):",
        pairs.assign(
            near_pop=pairs["near_pop"].map("{:,}".format),
            far_pop=pairs["far_pop"].map("{:,}".format),
            diff_pct=pairs["diff_pct"].map(pct),
        )[
            [
                "pair_id",
                "near_set_id",
                "near_city",
                "near_pop",
                "near_miles",
                "far_set_id",
                "far_city",
                "far_pop",
                "far_miles",
                "diff_pct",
                "displaced",
            ]
        ].to_string(index=False),
        "",
        "Miles to the nearest supportive state, by band and environment (median [min-max]):",
    ]
    groups = [
        (stratum, env, sample[(sample["stratum"] == stratum) & (sample["environment"] == env)])
        for stratum in design["strata"]
        for env in [anchor_env] + design["match_environments"]
    ]
    for stratum, env, group in groups:
        miles = group["miles_to_supportive"]
        lines.append(
            f"  {stratum:4s} {env:11s} {miles.median():6.1f} [{miles.min():.1f}-{miles.max():.1f}]"
        )
    lines += ["", "States by band and environment:"]
    for stratum, env, group in groups:
        counts = group["state_abbr"].value_counts()
        lines.append(
            f"  {stratum:4s} {env:11s} "
            + ", ".join(f"{abbr} {n}" for abbr, n in counts.items())
        )
    return lines


def build_report(
    sample, variants, slices, tests, pool, kff, places, design, pairs, far_pool
):
    """
    Return the report lines.

    Parameters
    ----------
    sample, variants, slices, tests, pool, pairs, far_pool : pandas.DataFrame
        The build script's outputs.
    design : dict
        sample_design.json.
    kff : pandas.DataFrame
        Output of toolkit.kff_policy.load_kff_environments().
    places : pandas.DataFrame
        labeled_places.csv.

    Returns
    -------
    list of str
        The report, one line per item.
    """
    anchor_env = tests.loc[tests["is_anchor"], "environment"].item()
    order, wide = sets_table(sample, anchor_env)
    n_sets = sample["set_id"].nunique()
    min_pop = design["min_pop"]
    excluded = kff[kff["environment"] == "excluded"]
    caps = list(variants["cap"].drop_duplicates())

    lines = [
        "matched_city_sample report",
        "",
        f"Sets: {n_sets} ({len(sample)} cities) in {design['n_pairs']} near/far pairs; "
        f"anchor environment: {anchor_env}",
        f"Near: under {design['near_miles']} miles from a {design['near_reference']} state; "
        f"far: over {design['far_miles']} miles (straight line)",
        f"Near anchor pool: {len(pool)} {anchor_env} places with at least {min_pop:,} people "
        f"({int(pool['pop_2025'].sum()):,} people in all; smallest {int(pool['pop_2025'].min()):,})",
        f"Far anchor pool: {len(far_pool)} {anchor_env} places with at least {min_pop:,} people",
        f"Per-state caps compared: {', '.join(caps)} (anchors are never capped)",
        f"KFF file: {kff['kff_file'].iloc[0]}",
    ]

    lines += heading("1. Legal environments and excluded states")
    for env in SAMPLE_ENVIRONMENTS + ["excluded"]:
        group = kff[kff["environment"] == env]
        statuses = "; ".join(sorted(group["kff_status"].unique()))
        lines.append(
            f"{env} ({len(group)} states): {', '.join(group.index)}  [{statuses}]"
        )
    excluded_places = places[places["environment"] == "excluded"]
    lines += [
        "",
        f"Excluded by default (KFF limits between 18 and 22 weeks LMP): "
        f"{', '.join(f'{name} ({abbr})' for abbr, name in excluded['state_name'].items())}.",
        f"They hold {len(excluded_places):,} places ({(excluded_places['pop_2025'] >= min_pop).sum()} with "
        f">= {min_pop:,} people); the largest are: "
        + ", ".join(
            f"{r.city_name}, {r.state_abbr} ({r.pop_2025:,})"
            for r in excluded_places.sort_values("pop_2025", ascending=False)
            .head(5)
            .itertuples()
        ),
    ]

    lines += heading("2. Anchor environment")
    lines += [tests.to_string(index=False), ""]
    agree = bool(tests.loc[tests["is_anchor"], "smallest_largest_city"].item())
    lines.append(
        f"{anchor_env} has the fewest states"
        + (
            " and the smallest largest city: the two tests agree."
            if agree
            else " but NOT the smallest largest city."
        )
    )

    lines += heading("3. Near and far from a supportive state")
    lines += near_far_lines(sample, pool, far_pool, pairs, places, design, anchor_env)

    lines += heading("4. Near anchors by cumulative share of population")
    width = slices["upper"].iloc[0] - slices["lower"].iloc[0]
    shown = slices.assign(
        midpoint=slices["midpoint"].round().astype(int).map("{:,}".format),
        adjustment=slices["adjustment"].fillna(""),
    )[["slice", "midpoint", "crossing_city", "chosen_city", "adjustment"]]
    lines += [
        f"Each slice holds {width:,.0f} people (near pool total / {design['n_pairs']}). The anchor is "
        "the city whose running sum first reaches the slice midpoint.",
        "",
        shown.to_string(index=False),
    ]

    lines += heading(
        f"5. The {n_sets} sets (largest anchor first; diff = match - anchor)"
    )
    lines.append(text_sets_table(wide, order))

    sample3 = add_size_third(sample)
    lines += heading(
        "6. Match quality (matched cities only; anchors are the reference)"
    )
    lines += [
        "Overall:",
        format_quality(match_quality(sample3)),
        "",
        "By environment:",
        format_quality(match_quality(sample3, by=["environment"])),
        "",
        "By band and environment:",
        format_quality(
            match_quality(
                sample3.sort_values("stratum", key=lambda s: s.map(design["strata"].index)),
                by=["stratum", "environment"],
            )
        ),
        "",
        "By environment and size third (sets 1-10, 11-20, 21-30):",
        format_quality(match_quality(sample3, by=["environment", "size_third"])),
    ]

    counts, summary = state_concentration(sample)
    lines += heading("7. Cities per state in each environment (uncapped sample)")
    lines += [
        summary.assign(top_share=summary["top_share"].map("{:.0%}".format)).to_string(
            index=False
        ),
        "",
    ]
    for env in order:
        group = counts[counts["environment"] == env]
        lines.append(
            f"{env}: "
            + ", ".join(f"{r.state_abbr} {r.n_cities}" for r in group.itertuples())
        )

    lines += heading("8. Per-state caps on matched cities")
    rows = []
    for cap, variant in variants.groupby("cap", sort=False):
        quality = match_quality(variant, by=["environment"]).set_index("environment")
        _, conc = state_concentration(variant)
        conc = conc.set_index("environment")
        for env in order[1:]:
            rows.append(
                {
                    "cap": cap,
                    "environment": env,
                    "n_states": conc.loc[env, "n_states"],
                    "top_state": f"{conc.loc[env, 'top_state']} {conc.loc[env, 'top_n']}",
                    "top_share": f"{conc.loc[env, 'top_share']:.0%}",
                    "median_abs_pct": f"{quality.loc[env, 'median_abs_pct'] * 100:.2f}%",
                    "max_abs_pct": f"{quality.loc[env, 'max_abs_pct'] * 100:.2f}%",
                    "within_5pct": quality.loc[env, "n_within_5pct"],
                    "cap_changed": quality.loc[env, "n_cap_changed"],
                }
            )
    lines += [pd.DataFrame(rows).to_string(index=False), ""]
    anchor_conc = state_concentration(sample[sample["role"] == "anchor"])[1].iloc[0]
    lines += [
        f"Anchors ({anchor_env}) are the same under every cap: {anchor_conc['n_states']} states, "
        f"top state {anchor_conc['top_state']} with {anchor_conc['top_n']} of {n_sets}.",
        "",
        "Cities that change under each cap (uncapped -> capped, with % difference from the anchor):",
    ]
    changes = cap_changes(variants)
    lines.append(changes.to_string(index=False) if not changes.empty else "  none")

    lines += heading("9. Flags for a human to judge")
    far_pairs = pairs[pairs["diff_pct"].abs() > LARGE_GAP_PCT]
    lines += [
        f"Far anchors more than {LARGE_GAP_PCT:.0%} from their near partner ({len(far_pairs)}):",
        far_pairs[["pair_id", "near_city", "near_pop", "far_city", "far_pop", "diff_pct"]]
        .assign(diff_pct=far_pairs["diff_pct"].map(pct))
        .to_string(index=False)
        if not far_pairs.empty
        else "  none",
        "",
    ]
    matches = sample[sample["role"] == "match"]
    far = matches[matches["diff_pct"].abs() > LARGE_GAP_PCT]
    flag_columns = [
        "set_id",
        "stratum",
        "environment",
        "city_name",
        "state_abbr",
        "pop_2025",
        "anchor_pop",
        "diff_pct",
    ]
    lines += [
        f"Matches more than {LARGE_GAP_PCT:.0%} from their anchor ({len(far)}):",
        far[flag_columns]
        .assign(diff_pct=far["diff_pct"].map(pct))
        .to_string(index=False)
        if not far.empty
        else "  none",
        "",
    ]
    displaced = matches[matches["displaced"]]
    lines += [
        f"Displaced matches: the closest city went to a larger anchor first ({len(displaced)}):",
        displaced[flag_columns]
        .assign(diff_pct=displaced["diff_pct"].map(pct))
        .to_string(index=False)
        if not displaced.empty
        else "  none",
        "",
    ]
    small = matches[matches["pop_2025"] < min_pop]
    lines += [
        f"Matches under {min_pop:,} people ({len(small)}):",
        small[flag_columns].to_string(index=False) if not small.empty else "  none",
        "",
    ]
    special = sample[sample["record_flag"] != "ok"]
    lines += [
        f"Sampled cities whose Census record is a consolidated balance or a CDP ({len(special)}):",
        special[["set_id", "environment", "city_official", "record_flag"]].to_string(
            index=False
        )
        if not special.empty
        else "  none",
        "",
    ]
    anchor_states = set(kff.index[kff["environment"] == anchor_env])
    missing = sorted(
        anchor_states - set(sample.loc[sample["role"] == "anchor", "state_abbr"])
    )
    lines += [
        f"{anchor_env} states that supply no anchor: {', '.join(missing) if missing else 'none'}",
    ]
    for abbr in missing:
        largest = places[places["state_abbr"] == abbr].nlargest(1, "pop_2025").iloc[0]
        lines.append(
            f"  {abbr}: largest place {largest['city_name']} ({largest['pop_2025']:,})"
        )
    sampled_states = set(sample["state_abbr"]) | set(excluded.index)
    flagged = kff[kff["notes_mentions_litigation"] & kff.index.isin(sampled_states)]
    lines += [
        "",
        f"States in the sample (or excluded) whose KFF note mentions litigation ({len(flagged)}); "
        "the full notes are in results/reports/clean_kff_abortion_status_report.txt:",
    ]
    for abbr, row in flagged.iterrows():
        lines.append(
            f"  {abbr} [{row['environment']}]: {row['notes_text'][:300]}{'...' if len(row['notes_text']) > 300 else ''}"
        )
    return lines


def main():
    """
    Read the sample and write the report and Markdown table.
    """
    sample = pd.read_csv(
        SETS_PATH, dtype=READ_TYPES, keep_default_na=False, na_values=[""]
    )
    variants = pd.read_csv(
        VARIANTS_PATH, dtype=READ_TYPES, keep_default_na=False, na_values=[""]
    )
    slices = pd.read_csv(SLICES_PATH, dtype=READ_TYPES)
    tests = pd.read_csv(TESTS_PATH)
    pool = pd.read_csv(POOL_PATH, dtype=READ_TYPES)
    pairs = pd.read_csv(PAIRS_PATH, dtype=READ_TYPES)
    far_pool = pd.read_csv(FAR_POOL_PATH, dtype=READ_TYPES)
    places = pd.read_csv(PLACES_PATH, dtype=READ_TYPES)
    kff = load_kff_environments(KFF_PATH)
    kff["kff_file"] = pd.read_csv(KFF_PATH)["kff_file"].iloc[0]

    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    lines = build_report(
        sample, variants, slices, tests, pool, kff, places, design, pairs, far_pool
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")

    anchor_env = tests.loc[tests["is_anchor"], "environment"].item()
    order, wide = sets_table(sample, anchor_env)
    TABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TABLE_PATH.write_text(markdown_sets_table(wide, order) + "\n", encoding="utf-8")
    print(f"Wrote {TABLE_PATH}")


if __name__ == "__main__":
    main()
