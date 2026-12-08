# Tests

This directory contains unit tests and integration tests for code validation.
Tests ensure code correctness, prevent regressions, and document expected behavior of functions and scripts.

## Contents

- [`test_response_models.py`](test_response_models.py): Tests the per-provider response models, audit-name parsing, and one-row-per-pair response loading in `toolkit`, using small inline taxman 0.2.0 records with raw payloads copied from the pilot data.
- [`test_text_links.py`](test_text_links.py): Tests URL normalization in `toolkit.utils`, the links and website names `toolkit.text_links` finds in text (including non-websites such as emails and "Node.js"), and the citation-duplicate rule and run check in [`code/cleaning/build_link_events.py`](../cleaning/build_link_events.py).
- [`test_city_sample.py`](test_city_sample.py): Tests the city-name cleaning and city selection in [`code/cleaning/select_state_cities.py`](../cleaning/select_state_cities.py), the state abbreviations it takes from the `us` package, and the message-city parsing and download-file helpers in `toolkit.utils`.
- [`test_city_sampling.py`](test_city_sampling.py): Tests the size-stratified sample in `toolkit.city_sampling`: size-class boundaries, the reproducible and nested draw order within each state and size class, cell sizes, sampling weights, the weighted median, and sample sizes written as words.
- [`test_state_policy.py`](test_state_policy.py): Tests `toolkit.state_policy`: each state's Guttmacher category by abbreviation (DC included, missing states refused) and the friendly neighbors of total-ban states (no ban states, no "most restrictive" states, no point contacts).
- [`test_matched_sampling.py`](test_matched_sampling.py): Tests the matched sample in `toolkit.matched_sampling` (anchor environment, anchor selection by population share with moved-down and forced anchors, closest matching without reuse, ties by GEOID, the displaced and cap flags, the per-state cap and its error, matches that must share the anchor's band, pairing anchors with partners from a second pool, and the summaries), the matched sample's place names in `toolkit.place_names`, `toolkit.kff_policy.load_kff_environments`, and `toolkit.border_distance.miles_to_states`.
- [`test_llm_coding.py`](test_llm_coding.py): Tests the coding-task checks in `toolkit.llm_coding` (verbatim spans, schema errors, altered or missing items, role rules) on small place and domain batches.
- [`test_resources.py`](test_resources.py): Tests the resource-mention lexicon in `toolkit.resources`, including near misses such as "I need an abortion" and "Plan B".
- [`test_page_templates.py`](test_page_templates.py): Tests `toolkit.page_templates`: inlining a template's shared files and data, escaping closing script tags, and the errors for a missing data marker or a NaN.

## Other instructions

Run the tests with `uv run pytest code/tests`.
