# Archive: pilot-4cities

This directory holds the build script and templates of the three pilot-4cities pages (approach, response explorer, data brief), kept as a record of how the pages were made.

## Contents

- [`build_pilot_4cities_pages.py`](build_pilot_4cities_pages.py): Built the three self-contained pages from the processed audit and coding tables, inlining each page's data and libraries so it opens offline.
- [`templates/pilot-4cities/`](templates/pilot-4cities/): The page templates and the styles and helpers they share.

## Other instructions

The script starts with an `ARCHIVED` note and is otherwise unchanged, so its paths name the locations before the archive.
The tables it read are now in `data/processed/archive-pilot-4cities/`, the pages it wrote are in [`results/figures/interactive/archive-pilot-4cities/`](../../../results/figures/interactive/archive-pilot-4cities/), and the vendored libraries the templates inline stay shared in [`../templates/vendor/`](../templates/vendor/).
