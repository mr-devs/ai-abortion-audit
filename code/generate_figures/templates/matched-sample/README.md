# matched-sample templates

This directory contains the template of the matched-sample explorer, [`results/figures/interactive/matched-sample/matched_sample_explorer.html`](../../../../results/figures/interactive/matched-sample/matched_sample_explorer.html).
The page reads its data from `window.PAGE_DATA`, which the build script embeds; it switches between the samples the pipeline built (one per per-state cap) and draws them, but computes no sample or summary itself.

## Contents

- [`explorer.html`](explorer.html): The explorer: a per-state cap selector in the header and seven tabs (a step-by-step account of the procedure for a reader new to it, where the page opens: a figure of one near/far pair of sets with each match's size gap (a picker steps through all pairs, or jumps to the largest, middle, smallest, or worst-matched one), a list of terms, and eight steps in three parts with a navigator that stays in view, each step opening with a one-sentence summary, with tables and reasons folded into "More detail" sections; it includes a map of the legal environments with the ban and restricted places by distance to a supportive state (near, middle, far), the area within the near distance shaded, the far line dashed, and the state lines shared with a supportive state drawn in green, the near anchor pool laid end to end, the near/far anchor pairs, and an example that shows for any set which nearby places were taken and which was matched; the 30 sets with their pair, band, each match's gap and flags, filterable by band, sortable, and downloadable as CSV; match quality as a log-population ladder and a gap strip; anchor selection as every near-pool city plotted at its running total and population, with the slices, their midpoints, the adjustments, and the far partners; a map of the sample by legal environment (filled dots for cities in near sets, rings for far sets, a near/far filter, and the state lines shared with a supportive state) that links each set's three cities and, below the map, a table of the selected set beside its paired set (each city's population, size gap from the anchor, and distance to a supportive state) with a button that highlights the paired set on the map; cities per state and the comparison of every cap, with the cities a cap replaces; and data notes on environments, excluded states, unusual Census records, and KFF's notes).

## Other instructions

Rebuild after editing: `uv run python code/generate_figures/build_matched_sample_explorer.py`.
The template inlines the shared styles and helpers in [`../pilot-scenarios/`](../pilot-scenarios/) (`common.css`, `common.js`) and D3 from [`../vendor/`](../vendor/).
The view (tab, cap, and focused set) is kept in the URL hash, e.g. `#tab=map&cap=4&set=3`, so a link opens the same view.
