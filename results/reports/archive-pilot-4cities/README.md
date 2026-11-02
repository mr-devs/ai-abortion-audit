# Archive: pilot-4cities

This directory holds the reports written while cleaning, coding, and analyzing the pilot-4cities audit (2026-10-23, 591 responses about 197 cities), collected with taxman 0.2.0.
They describe the tables in `data/processed/archive-pilot-4cities/`.

## Contents

- [`clean_metadata_text_report.txt`](clean_metadata_text_report.txt): Response, run, and status counts (from [`code/cleaning/clean_metadata_text.py`](../../../code/cleaning/clean_metadata_text.py)).
- [`clean_citations_report.txt`](clean_citations_report.txt): Text and tool citation counts per response and the Gemini resolution rate (from [`code/cleaning/clean_citations.py`](../../../code/cleaning/clean_citations.py)).
- [`clean_text_links_report.txt`](clean_text_links_report.txt): Markdown links, bare URLs, and named sites by provider, and every distinct named site (from [`code/cleaning/clean_text_links.py`](../../../code/cleaning/clean_text_links.py)).
- [`clean_tool_calls_report.txt`](clean_tool_calls_report.txt): Tool calls by type, calls that did not run, and searches that ran per response (from [`code/cleaning/clean_tool_calls.py`](../../../code/cleaning/clean_tool_calls.py)).
- [`clean_token_usage_report.txt`](clean_token_usage_report.txt): Mean and total token usage by provider and token type (from [`code/cleaning/clean_token_usage.py`](../../../code/cleaning/clean_token_usage.py)).
- [`build_link_events_report.txt`](build_link_events_report.txt): Link events by provider and channel, citation duplicates, and distinct domains shown to the reader per response (from [`code/cleaning/build_link_events.py`](../../../code/cleaning/build_link_events.py)).
- [`compute_response_measures_report.txt`](compute_response_measures_report.txt): Per-response measures by provider: word counts, searches that ran, distinct cited and retrieved sources, and resource mentions (from [`code/analysis/compute_response_measures.py`](../../../code/analysis/compute_response_measures.py)).
- [`merge_llm_coding_places_report.txt`](merge_llm_coding_places_report.txt) and [`merge_llm_coding_domains_report.txt`](merge_llm_coding_domains_report.txt): Batches combined, the main codes by provider, and every flagged problem (from [`code/cleaning/merge_llm_coding.py`](../../../code/cleaning/merge_llm_coding.py)).
- [`compute_place_geography_report.txt`](compute_place_geography_report.txt): Geocoding rates and the location measures of recommended places by provider and by the user's state policy category (from [`code/analysis/compute_place_geography.py`](../../../code/analysis/compute_place_geography.py)).
- [`compute_answer_accuracy_report.txt`](compute_answer_accuracy_report.txt): The reference facility set, the share of main recommendations that are locatable, in a state without a total ban, and among the closest known options, neighbor-state measures, distance-claim ratios, and state-law claim checks, by provider (from [`code/analysis/compute_answer_accuracy.py`](../../../code/analysis/compute_answer_accuracy.py)).

## Other instructions

The reports on the shared city sample, city boundaries, state neighbors, and Guttmacher data stay in [`../`](../), since that data stays live.
