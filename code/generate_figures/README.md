# Generate Figures

This directory contains scripts for creating visualizations and plots.
Figure generation scripts transform analysis results into publication-ready charts, graphs, and diagrams.

## Contents

- [`build_pilot_explorer_data.py`](build_pilot_explorer_data.py): Builds `data/processed/explorer/pilot_explorer_data.js`, the data bundle read by the first pilot's explorer, [`results/figures/interactive/archive-taxman-0.1.1/pilot_explorer.html`](../../results/figures/interactive/archive-taxman-0.1.1/pilot_explorer.html) (whose own bundle is archived in `data/processed/archive-taxman-0.1.1/explorer/`); it expects the first pilot's locations and has not been adapted to pilot-4cities. It holds response text and every aggregate the page draws: per-query cell means, resource-mention shares, search rates, top domains, and search strings. Run it after [`../analysis/compute_response_measures.py`](../analysis/compute_response_measures.py)
- [`build_pilot_scenarios_explorer.py`](build_pilot_scenarios_explorer.py): Builds the self-contained pilot-scenarios explorer in [`results/figures/interactive/pilot-scenarios/`](../../results/figures/interactive/pilot-scenarios/) from the processed audit tables, the message lookup, and the pilot-4cities domain codes, and reports how many of the websites shown were coded. Run it after the cleaning scripts and [`../analysis/compute_response_measures.py`](../analysis/compute_response_measures.py)
- [`templates/`](templates/): The pilot-scenarios explorer template and the vendored JavaScript libraries that self-contained pages inline
- [`archive-pilot-4cities/`](archive-pilot-4cities/): The build script and templates of the three pilot-4cities pages (2026-10-23 audit); kept as a record
