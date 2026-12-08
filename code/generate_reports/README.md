# Generate Reports

This directory contains scripts for generating simple text-based statistical reports summarizing key findings and metrics.
Scripts create text reports that output to the results/reports directory.

## Contents

- [`report_matched_city_sample.py`](report_matched_city_sample.py): Reports on the matched city sample: legal environments and excluded states, the anchor environment, the near and far bands (distance to a supportive state, by state, and the near/far anchor pairs), anchor selection, the 30 sets with their populations and match gaps, match quality, cities per state, the per-state cap comparison, and flags for a human to judge; also writes the sets as a Markdown table.

## Other instructions

Run a report script after the scripts whose outputs it reads, e.g. `uv run python code/generate_reports/report_matched_city_sample.py` after [`code/cleaning/build_matched_city_sample.py`](../cleaning/build_matched_city_sample.py) (see [`code/cleaning/README.md`](../cleaning/README.md) for the full order).
