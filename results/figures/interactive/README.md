# Interactive

This directory contains interactive, browser-based views of the audit data.
Both pilots' pages so far are archived: the pilot-4cities pages are self-contained HTML files, and the first pilot's explorer reads a separate data bundle.

## Contents

- [`archive-pilot-4cities/`](archive-pilot-4cities/): Three self-contained pages for the pilot-4cities audit (2026-10-23; approach, response explorer, data brief), built by the archived [`code/generate_figures/archive-pilot-4cities/build_pilot_4cities_pages.py`](../../../code/generate_figures/archive-pilot-4cities/build_pilot_4cities_pages.py). Each opens with a double-click, with no server or internet connection, and can be shared as a single file.
- [`archive-taxman-0.1.1/`](archive-taxman-0.1.1/): The D3 explorer of the first pilot (2026-10-04, 270 responses), collected with taxman 0.1.1, which reads its bundle from `data/processed/archive-taxman-0.1.1/explorer/`.

## Other instructions

[`code/generate_figures/build_pilot_explorer_data.py`](../../../code/generate_figures/build_pilot_explorer_data.py) builds the first pilot's bundle shape (queries asked with no location, about Houston, and about Portland) into `data/processed/explorer/`; it has not been adapted to pilot-4cities.
