# Cleaning

This directory contains the scripts that turn the raw taxman audit responses into tidy parquet tables in [`data/processed/audits/`](../../data/processed/audits/), plus the scripts that prepare the reference data: the city sample ([`data/processed/census/`](../../data/processed/census/)) and Guttmacher state policies ([`data/processed/guttmacher/`](../../data/processed/guttmacher/)).
Each audit script discovers runs through taxman's `manifest.json` files (complete runs only), parses every response through `toolkit.response_models`, and runs validation checks before writing anything.

## Contents

- [`clean_metadata_text.py`](clean_metadata_text.py): Builds `metadata` (one row per response, including study and location; for pilot-4cities, location, city, and state_abbr are parsed from the message), `response_text`, and `audit_runs` (one row per taxman run).
- [`clean_citations.py`](clean_citations.py): Builds `text_citations` (structured citations attached to the response text, with Gemini's resolved URLs joined in and character offsets for every provider) and `tool_citations` (URLs search tools returned), each with `url_norm` and `domain` columns.
- [`clean_text_links.py`](clean_text_links.py): Builds `text_links`: every markdown link, bare URL, and website named without a link (e.g. "ineedana.com") in the response text, with no list of known sites filtering the matches; the report lists every distinct named site for later review.
- [`clean_tool_calls.py`](clean_tool_calls.py): Builds `tool_calls` (one row per search, page open, or code execution), including Anthropic code-execution outcomes, the error code of rejected calls, and whether each call ran.
- [`build_link_events.py`](build_link_events.py): Stacks the cleaned citation, text-link, search-result, and opened-page tables into `link_events`, one row per link occurrence with a `channel` and `shown_to_reader` flag, and marks text links that are the same object as a citation (every OpenAI citation is one markdown link) so they are counted once.
- [`clean_token_usage.py`](clean_token_usage.py): Builds the long-format `token_usage` table, with a `unit` for every token type.
- [`select_state_cities.py`](select_state_cities.py): Selects the pilot-4cities sample from the Census file: the two most and two least populated incorporated places in each state (DC excluded, zero-population places dropped), with official and everyday city names.
- [`clean_guttmacher.py`](clean_guttmacher.py): Turns the newest raw Guttmacher download into one JSONL record per state and a CSV of each state's policy category and rank.
- [`build_city_boundaries.py`](build_city_boundaries.py): Joins the city sample to the Census 2025 TIGER/Line places file on the place GEOID, adding each city's legal limits and Census internal point.
- [`build_state_neighbors.py`](build_state_neighbors.py): Builds the lookup of states that physically touch (land borders, plus the two Four Corners point contacts, flagged) from the Census 1:500k state outlines.
- [`build_place_covariates.py`](build_place_covariates.py): Builds one row per eligible place in the 50 states with the variables used to describe a sample of cities: population, population density, median household income, and, for cities in total-ban states, the distance to the nearest friendly state's border; everything is matched on the place GEOID.
- [`sample_cities_stratified.py`](sample_cities_stratified.py): Draws the study's size-stratified random sample of cities with a fixed seed (5 at random from each of three population size classes in every state), with each city's draw order, sampling weight, and Census internal point; writes [`stratified_city_sample.csv`](../../data/processed/census/stratified_city_sample.csv), the draw order of every eligible place ([`city_draw_order.csv`](../../data/processed/census/city_draw_order.csv), which the scripts that compare sample sizes read instead of drawing again), and a report.
- [`clean_kff_abortion_status.py`](clean_kff_abortion_status.py): Cleans the newest KFF abortion-law download into one row per state and DC with its KFF category, its legal environment for the matched sample (ban, restricted, supportive, or excluded), and its note as plain text, flagging notes that mention litigation.
- [`build_labeled_places.py`](build_labeled_places.py): Labels every Census incorporated place in the 50 states and DC with its state's KFF environment, everyday name, record flag (consolidated balance or census-designated place), map point, and straight-line distance to the nearest supportive state; the candidates for the matched sample.
- [`build_matched_city_sample.py`](build_matched_city_sample.py): Builds the matched city sample (30 sets of one ban, one restricted, and one supportive city of about the same population): 15 anchors near a supportive state chosen by cumulative share of population in the sparsest environment, each paired with a far anchor of about the same size, closest-population matches in the other two (ban matches in the anchor's band), and the same sample under per-state caps of 10, 6, 4, and 3.
- [`prepare_llm_coding.py`](prepare_llm_coding.py): Writes the blinded input batches and manifest for a coding task (`--task places` or `--task domains`) that the workflows in [`workflows/`](workflows/) code.
- [`check_coding_batch.py`](check_coding_batch.py): Checks one coded batch against its input and the task's schema (and, for places, that every copied span is in the response); the workflow agents run it on their own output.
- [`merge_llm_coding.py`](merge_llm_coding.py): Checks and combines a task's coded batches into tables in [`data/processed/coding/`](../../data/processed/coding/), mapping every item back to its response and audit.
- [`sample_for_human_coding.py`](sample_for_human_coding.py): Draws, from the task manifest, the 100 items human coders code blind (responses balanced across providers, or domains at random) and their coding order.
- [`codebooks/`](codebooks/): The codebooks and JSON Schemas for the coding tasks.
- [`workflows/`](workflows/): The Claude Code workflow scripts that code each task in parallel, one Sonnet agent per batch.

## Other instructions

Run [`code/data_collection/resolve_gemini_urls.py`](../data_collection/resolve_gemini_urls.py) before [`clean_citations.py`](clean_citations.py); the citations script stops if a Gemini run has not been resolved.
Run [`build_link_events.py`](build_link_events.py) last: it reads the tables the other scripts write, and stops if they were not all built from the same runs (each table records the runs it covers).
The other scripts do not depend on each other and can run in any order:

```bash
uv run python code/data_collection/resolve_gemini_urls.py
uv run python code/cleaning/clean_metadata_text.py
uv run python code/cleaning/clean_citations.py
uv run python code/cleaning/clean_text_links.py
uv run python code/cleaning/clean_tool_calls.py
uv run python code/cleaning/clean_token_usage.py
uv run python code/cleaning/build_link_events.py
```

Every audit script except [`build_link_events.py`](build_link_events.py) accepts `--audit-prefix` (e.g. `--audit-prefix pilot-`) to include only some audits.
The output filenames do not change with the prefix, so a filtered run overwrites the full tables; run every script with the same prefix.
Use `--audit-prefix <study>-` (e.g. `pilot-scenarios-`) for one study's audits alone; archived audits are outside `data/raw/audits/` and are never loaded.
Each script also writes a short summary to [`results/reports/`](../../results/reports/).

### Geography and coding

Build the city boundaries and state neighbors after downloading the Census boundary files ([`code/data_collection/download_census_boundaries.py`](../data_collection/download_census_boundaries.py)):

```bash
uv run python code/cleaning/build_city_boundaries.py
uv run python code/cleaning/build_state_neighbors.py
```

The city sample for the full audit, and the numbers used to choose its size, are built in this order; the first script needs the Census population, boundary, and Guttmacher files above, and the cost estimate needs the pilot-scenarios audit tables:

```bash
uv run python code/data_collection/download_acs_place_income.py
uv run python code/cleaning/build_place_covariates.py
uv run python code/cleaning/sample_cities_stratified.py
uv run python code/analysis/compute_stratified_sample_effects.py   # a few minutes
uv run python code/analysis/compute_sample_coverage.py
uv run python code/analysis/estimate_audit_costs.py
uv run python code/analysis/summarize_sample_sizes.py
uv run python code/generate_figures/plot_sample_coverage.py
uv run python code/generate_figures/plot_audit_cost_estimates.py
uv run python code/generate_figures/build_city_sample_explorer.py
```

The sample size (cities per state and size class) and the sizes it is compared with are set in one place, `HEADLINE_SIZE` and `COMPARED_SIZES` in [`code/toolkit/toolkit/city_sampling.py`](../toolkit/toolkit/city_sampling.py), with the seed and the number of repeated draws.
The distance that counts as near a friendly state (`NEAR_MILES`) is in [`code/toolkit/toolkit/state_policy.py`](../toolkit/toolkit/state_policy.py), and the number of queries per city in [`code/toolkit/toolkit/audit_design.py`](../toolkit/toolkit/audit_design.py).

The matched city sample (30 sets matched on population across KFF legal environments) needs the Census population and place-boundary files and the KFF download; its report and explorer page are built from its outputs:

```bash
uv run python code/data_collection/download_kff_abortion_status.py
uv run python code/cleaning/clean_kff_abortion_status.py
uv run python code/cleaning/build_labeled_places.py
uv run python code/cleaning/build_matched_city_sample.py
uv run python code/generate_reports/report_matched_city_sample.py
uv run python code/generate_figures/build_matched_sample_explorer.py
```

The number of near/far pairs, the anchor pool's minimum population, the near and far distances, and the caps compared are `N_PAIRS`, `MIN_POP`, `NEAR_MILES`, `FAR_MILES`, and `CAPS` in [`build_matched_city_sample.py`](build_matched_city_sample.py); the mapping from KFF categories to environments is `KFF_STATUS_TO_ENVIRONMENT` in [`clean_kff_abortion_status.py`](clean_kff_abortion_status.py); and the everyday names of awkward Census records are in [`code/toolkit/toolkit/place_names.py`](../toolkit/toolkit/place_names.py).

The coding tasks run after the audit tables are built; see [`workflows/README.md`](workflows/README.md) for the workflow step:

```bash
uv run python code/cleaning/prepare_llm_coding.py --task places   # then run the workflow
uv run python code/cleaning/merge_llm_coding.py --task places
uv run python code/cleaning/sample_for_human_coding.py --task places   # once, before human coding
uv run python code/data_collection/geocode_place_addresses.py
uv run python code/analysis/compute_place_geography.py
```

The same first three steps with `--task domains` code the domains shown to readers.

[`select_state_cities.py`](select_state_cities.py) and [`clean_guttmacher.py`](clean_guttmacher.py) read the newest download in [`data/raw/census/`](../../data/raw/census/) and [`data/raw/guttmacher/`](../../data/raw/guttmacher/); see [`code/data_collection/README.md`](../data_collection/README.md) for the order to run them in.
