# Data Collection

This directory contains scripts for gathering and downloading data from various sources.
Data collection scripts handle API calls, web scraping, file downloads, and other data acquisition tasks.

## Contents

- [`write_pilot_scenarios_messages.py`](write_pilot_scenarios_messages.py): Writes the pilot-scenarios taxman message file (144 queries crossing three pregnancy intents with location, age, and stage of pregnancy) and its lookup table of each message's id and design variables, with each city's state labeled from the Guttmacher data.
- [`run_pilot_scenarios_audits.sh`](run_pilot_scenarios_audits.sh): Runs the three `pilot-scenarios-<provider>` audits in parallel, then resolves the Gemini citation links.
- [`write_pilot_costs_messages.py`](write_pilot_costs_messages.py): Writes the pilot-costs taxman message file (12 queries: two for each pilot condition, with one large and one small city where a city is named) and its lookup table; checks that the small cities are the first drawn in the study's sample and that the other messages match pilot-scenarios messages.
- [`run_pilot_costs_audits.sh`](run_pilot_costs_audits.sh): Runs the twelve `pilot-costs-<provider>-<model>` audits in parallel (144 requests), then resolves the Gemini citation links.
- [`download_census_city_populations.py`](download_census_city_populations.py): Downloads the Census Bureau's 2020-2025 city and town population estimates (`sub-est2025.csv`, saved as UTF-8) and its column documentation (`SUB-EST2025.pdf`) to timestamped files; skips any file already downloaded.
- [`download_census_metro_micro.py`](download_census_metro_micro.py): Downloads OMB's July 2023 metropolitan/micropolitan statistical area delineation files from the Census (List 1: counties to CBSAs; List 2: principal cities) and OMB Bulletin 23-01 to timestamped files; skips any file already downloaded. Not yet used by any other script.
- [`download_census_boundaries.py`](download_census_boundaries.py): Downloads the Census 2025 TIGER/Line places (city limits and internal points) and state outlines, and the 1:500k state outlines, through the `pygris` package, to timestamped GeoParquet files; skips any file already downloaded.
- [`download_acs_place_income.py`](download_acs_place_income.py): Downloads the ACS 2020-2024 5-year median household income table (B19013), which has a row for every place, from the Census table-based Summary File (no API key needed) to a timestamped file; skips the download if one exists.
- [`download_usda_ruca.py`](download_usda_ruca.py): Downloads the USDA ERS 2020 Rural-Urban Commuting Area (RUCA) codes for census tracts (saved as UTF-8) to a timestamped file; skips the download if one exists. Not yet used by any other script.
- [`geocode_place_addresses.py`](geocode_place_addresses.py): Geocodes the street addresses of the in-person places the responses recommended with the US Census Geocoder, falling back to Nominatim, appending every result to caches so no address is sent twice.
- [`human_code.py`](human_code.py): The terminal tool human coders use to code the sampled items blind, following the same codebook and schema as the agents; it checks every answer as it is entered and saves each finished item at once, so a session can stop and restart.
- [`download_guttmacher.py`](download_guttmacher.py): Downloads the state data behind Guttmacher's abortion policy map to a timestamped raw JSON file; exits if a download already exists.
- [`download_kff_abortion_status.py`](download_kff_abortion_status.py): Downloads the state data (CSV) and chart page behind KFF's "Status of Abortion Laws in the United States" map (Datawrapper chart `Q43DW`, pinned to version 165) to timestamped files, warning if KFF has published a newer version; skips any file already downloaded. Not yet used by any other script.
- [`resolve_gemini_urls.py`](resolve_gemini_urls.py): Resolves the Google redirect URLs that Gemini cites to the URLs Google cited (one HEAD request per link, reading the 302 `Location` header), writing `resolved_urls.jsonl` into each Gemini run directory; resolves only successful responses and skips those already resolved, so a failure that a later collect fills in is resolved on the next run.
- [`archive-pilot-4cities/`](archive-pilot-4cities/): The message writer and runner of the pilot-4cities audit (2026-10-23); kept as a record.
- [`archive-taxman-0.1.1/`](archive-taxman-0.1.1/): The runner that collected the first pilot with taxman 0.1.1 (`run_pilot_audits.sh`); kept as a record, it no longer runs.

## Other instructions

Each runner does all of the data collection for its pilot: it runs the audits and then resolves the Gemini citation links that [`code/cleaning/clean_citations.py`](../cleaning/clean_citations.py) needs.
Run the pilot-scenarios one from anywhere with:

```bash
# Once per machine, if data/processed/guttmacher/ is empty:
uv run python code/data_collection/download_guttmacher.py
uv run python code/cleaning/clean_guttmacher.py
# Only if the design changes:
uv run python code/data_collection/write_pilot_scenarios_messages.py
bash code/data_collection/run_pilot_scenarios_audits.sh
```

The message writer labels each city's state from the processed Guttmacher file, so that file must exist before it runs.

The pilot-costs audit, which measures what each model bills, runs the same way:

```bash
# Only if the design changes (needs the Guttmacher file, city_draw_order.csv, and the pilot-scenarios lookup):
uv run python code/data_collection/write_pilot_costs_messages.py
bash code/data_collection/run_pilot_costs_audits.sh
```

Both runners run taxman through `uv run`, so they use the version pinned in [`uv.lock`](../../uv.lock) (run `uv sync` first), and the API key environment variables named in the audit files must be set.
Keep the terminal open until it finishes; closing it stops the runs.
A runner exits 1, naming the audits, if any `taxman collect` failed outright (for example a missing API key) or got no successful response; failed requests within a run show in its ok/error counts instead.
If a run is interrupted, run the script again: taxman finishes each audit's latest run, sending only the responses it is missing or that failed.

To resolve Gemini citation links on their own (e.g. after an interrupted run):

```bash
uv run python code/data_collection/resolve_gemini_urls.py  # optional: --audit-prefix <study>-
```

### Human coding

Coders read the task's codebook in [`code/cleaning/codebooks/`](../cleaning/codebooks/) first, then run, with their initials:

```bash
uv run python code/data_collection/human_code.py --task places --coder md
uv run python code/data_collection/human_code.py --task domains --coder md
```

Run the same command again to continue where you stopped; add `--recode <item_id>` to code a saved item again.

### Shared inputs

The city sample (used by pilot-4cities and by the geography code) is built in this order:

```bash
uv run python code/data_collection/download_census_city_populations.py
uv run python code/cleaning/select_state_cities.py
```

The Guttmacher policy data, used to label each state's policy, is separate:

```bash
uv run python code/data_collection/download_guttmacher.py
uv run python code/cleaning/clean_guttmacher.py
```

The download scripts never overwrite: if a file was already downloaded, they warn and skip it.
Delete the existing file to download it again.
