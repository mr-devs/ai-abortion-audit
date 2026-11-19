# Toolkit Package

Core package modules containing reusable utility functions, data models, and metrics for the project.

## Contents

- [`__init__.py`](__init__.py): Package initialization file that imports all submodules
- [`loading.py`](loading.py): Finds complete taxman runs through their `manifest.json` files, loads their responses as response models (one per message and repeat, keeping the final row when a later collect re-sent a failure), parses study/location from audit names, reads Gemini's `resolved_urls.jsonl` files, and tags cleaned tables with the runs they were built from
- [`response_models/`](response_models/): Per-provider data models (Anthropic, OpenAI, Gemini) that extract text, citations, tool calls, token usage, and stop info from taxman response records
- [`text_links.py`](text_links.py): Finds the markdown links, bare URLs, and websites named without a link (checked against the public suffix list) in a response's text, with each match's character offsets
- [`llm_coding.py`](llm_coding.py): Writes the shuffled input batches of a codebook coding task and checks a coded batch against its input and JSON Schema, including that every copied span appears in the response
- [`city_sampling.py`](city_sampling.py): The size-stratified random sample of cities: the three population size classes, the study's seed and compared sample sizes, the number of repeated draws, cell sizes, the random draw order within each state and size class, sampling weights, and a weighted median
- [`state_policy.py`](state_policy.py): Each state's Guttmacher policy category, rank, and total-ban flag by state abbreviation, the friendly neighboring states of every total-ban state, and the distance that counts as near one (`NEAR_MILES`)
- [`audit_design.py`](audit_design.py): The design of the full audit's queries: intents, ages, stages, repeats, and the number of queries per city and sent once
- [`page_templates.py`](page_templates.py): Fills the HTML templates of the self-contained interactive pages: inlines the style and script files a template names and embeds the page's data
- [`resources.py`](resources.py): Keyword lexicon of abortion-access resources (AbortionFinder, NAF hotline, Plan C, crisis pregnancy centers, and others) and a function that finds which ones a response names; patterns are JavaScript-compatible so the explorer highlights the same matches
- [`utils.py`](utils.py): Utility functions including logging setup, domain extraction, URL normalization for matching the same page across sources, parsing the city a pilot-4cities message names, JSONL file loading, and the timestamped filenames that download scripts use to save files and find earlier downloads
- [`metrics.py`](metrics.py): Convenience metric functions for data analysis
- [`data_models.py`](data_models.py): Data models for API response processing
