# Sample Coverage

This directory contains the figures that present the city sample for the full audit, drawn by [`code/generate_figures/plot_sample_coverage.py`](../../../code/generate_figures/plot_sample_coverage.py).
The sample takes cities at random from each of three population size classes in every state; the study's sample has 5 per state and size class, and the figures set it beside 3 and 7.

## Contents

- [`sample_map.png`](sample_map.png): A map of the study's sample by size class, with total-ban states shaded and the band within 40 miles of a friendly state tinted
- [`sample_size_decision_table.png`](sample_size_decision_table.png): The size, estimated cost, coverage, and precision of the sample at 3, 5, and 7 cities per state and size class
- [`sample_coverage.png`](sample_coverage.png): The number of sampled cities in each range of population, density, median household income, and distance to a friendly state, at each of the three sample sizes
- [`sample_comparison_groups.png`](sample_comparison_groups.png): Sampled cities by the state's Guttmacher policy category and size class, and, for total-ban states, by nearness to a friendly state and size class, at each of the three sample sizes
- [`sample_cost_vs_precision.png`](sample_cost_vs_precision.png): The margin of error of national estimates from the weighted sample against the estimated API cost, with the three sample sizes marked
