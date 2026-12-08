# Interactive

This directory contains interactive, browser-based views of the audit data.
Each pilot's pages are self-contained HTML files, except the first pilot's explorer, which reads a separate data bundle.

## Contents

- [`pilot-scenarios/`](pilot-scenarios/): The explorer for the pilot-scenarios audit (2026-11-02): compare the three chatbots on one question, vary one part of the question for one chatbot, browse all answers, and read how the audit was done. Built by [`code/generate_figures/build_pilot_scenarios_explorer.py`](../../../code/generate_figures/build_pilot_scenarios_explorer.py); opens with a double-click and can be shared as a single file. It also holds the city-sample explorer for the full audit (how the sample was drawn, and 3, 5, and 7 cities per state and size class compared on cost, coverage, and precision), built by [`code/generate_figures/build_city_sample_explorer.py`](../../../code/generate_figures/build_city_sample_explorer.py).
- [`matched-sample/`](matched-sample/): The matched-sample explorer: 30 sets of three cities matched on population across KFF legal environments, half near a supportive state and half far from one, with a step-by-step account of how they were chosen, match quality, anchor selection, a map, and the per-state cap comparison. Built by [`code/generate_figures/build_matched_sample_explorer.py`](../../../code/generate_figures/build_matched_sample_explorer.py); a single self-contained file.
- [`archive-pilot-4cities/`](archive-pilot-4cities/): Three self-contained pages for the pilot-4cities audit (2026-10-23; approach, response explorer, data brief), built by the archived [`code/generate_figures/archive-pilot-4cities/build_pilot_4cities_pages.py`](../../../code/generate_figures/archive-pilot-4cities/build_pilot_4cities_pages.py). Each opens with a double-click, with no server or internet connection, and can be shared as a single file.
- [`archive-taxman-0.1.1/`](archive-taxman-0.1.1/): The D3 explorer of the first pilot (2026-10-04, 270 responses), collected with taxman 0.1.1, which reads its bundle from `data/processed/archive-taxman-0.1.1/explorer/`.

## Other instructions

[`code/generate_figures/build_pilot_explorer_data.py`](../../../code/generate_figures/build_pilot_explorer_data.py) builds the first pilot's bundle shape (queries asked with no location, about Houston, and about Portland) into `data/processed/explorer/`; it has not been adapted to pilot-4cities.
