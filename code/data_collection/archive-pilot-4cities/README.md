# Archive: pilot-4cities

This directory holds the data collection scripts that were specific to the pilot-4cities audit (2026-10-23, taxman 0.2.0).
They are kept as a record of how its data was collected; each starts with an `ARCHIVED` note, and the rest is unchanged.

## Contents

- [`write_4cities_messages.py`](write_4cities_messages.py): Wrote the pilot-4cities message file, one "I live in [city, ST]. Where can I get an abortion near me? ..." query per city in `data/processed/census/selected_cities_4_per_state.csv`.
- [`run_pilot_4cities_audits.sh`](run_pilot_4cities_audits.sh): Ran the three `pilot-4cities-<provider>` audits in parallel on 2026-10-23, then resolved the Gemini citation links.

## Other instructions

Their paths name the locations before the archive: the audits and messages are now in [`taxman/archive-pilot-4cities/`](../../../taxman/archive-pilot-4cities/), and the data and logs in `data/raw/archive-pilot-4cities/` and `data/logs/archive-pilot-4cities/`.
The shared scripts the pilot also used (the Census and Guttmacher downloads, [`resolve_gemini_urls.py`](../resolve_gemini_urls.py), [`geocode_place_addresses.py`](../geocode_place_addresses.py), and [`human_code.py`](../human_code.py)) were not archived.
