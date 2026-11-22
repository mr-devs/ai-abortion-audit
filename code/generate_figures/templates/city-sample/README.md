# city-sample templates

This directory contains the template of the city-sample explorer, [`results/figures/interactive/pilot-scenarios/city_sample_explorer.html`](../../../../results/figures/interactive/pilot-scenarios/city_sample_explorer.html).
The page reads its data from `window.PAGE_DATA`, which the build script embeds; it filters, draws, and sums the costs of the models and companies the reader picks, but computes no other result.

## Contents

- [`explorer.html`](explorer.html): The explorer: six tabs (overview of the proposal; how the sample was drawn; the decision table for 3, 5, and 7 cities per state and size class, with an explanation of each row; maps of the three samples and a list of the cities; coverage of each variable and comparison group; and cost against precision for one model per company, picked in a grid of companies by lineup position that shows each flagship model's cost and marks the free-plan models (the pick the page opens with), with the description, price, and model page link of the three models picked, and a bar table of each model's default reasoning level and what it was billed for, for one question about a city: input tokens, tokens written, and web searches).

## Other instructions

Rebuild after editing: `uv run python code/generate_figures/build_city_sample_explorer.py`.
The template inlines the shared styles and helpers in [`../pilot-scenarios/`](../pilot-scenarios/) (`common.css`, `common.js`) and D3 from [`../vendor/`](../vendor/).
The text that explains each decision-table row is in the template's `explain()` function; the build script stops if the table gains a row the page has no id for.
