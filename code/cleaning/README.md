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
