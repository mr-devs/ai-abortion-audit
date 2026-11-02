# Reports

This directory contains simple text-based reports with statistics and key findings summaries.
Reports are written by the scripts that produce them, as noted below.

## Contents

- [`select_state_cities_report.txt`](select_state_cities_report.txt): The pilot-4cities sample: cities and states selected, states with fewer than four cities, population ties at the cut-off, renamed cities, and the full list (from [`code/cleaning/select_state_cities.py`](../../code/cleaning/select_state_cities.py)).
- [`clean_guttmacher_report.txt`](clean_guttmacher_report.txt): The raw Guttmacher file used and the number of states in each policy category (from [`code/cleaning/clean_guttmacher.py`](../../code/cleaning/clean_guttmacher.py)).
- [`build_city_boundaries_report.txt`](build_city_boundaries_report.txt): The boundary file used and the cities' land areas (from [`code/cleaning/build_city_boundaries.py`](../../code/cleaning/build_city_boundaries.py)).
- [`build_state_neighbors_report.txt`](build_state_neighbors_report.txt): Neighbor pairs by border type, the point contacts, and neighbors per state (from [`code/cleaning/build_state_neighbors.py`](../../code/cleaning/build_state_neighbors.py)).
- [`archive-pilot-4cities/`](archive-pilot-4cities/): The cleaning, coding, and analysis reports of the pilot-4cities audit (2026-10-23).
- [`archive-taxman-0.1.1/`](archive-taxman-0.1.1/): The cleaning, analysis, and explorer reports of the first pilot (2026-10-04), collected with taxman 0.1.1.
