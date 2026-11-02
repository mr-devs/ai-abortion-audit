# pilot-scenarios templates

This directory contains the template of the pilot-scenarios explorer in [`results/figures/interactive/pilot-scenarios/`](../../../../results/figures/interactive/pilot-scenarios/), and the styles and helpers it uses.
The page reads its data from `window.PAGE_DATA`, which the build script embeds; it filters, renders, and highlights, but computes no results of its own beyond counting search matches.

## Contents

- [`explorer.html`](explorer.html): The explorer: four tabs (compare the three chatbots on one scenario; vary one thing for one chatbot; browse, filter, and sort all answers; and how the audit was done), the scenario picker, the answer cards (text, citations, sites shown, searches run), and the coloring of links by website type.
- [`common.css`](common.css): Styles and color tokens for light and dark mode; the six website-type colors are categorical slots 1-6 of the dataviz reference palette, validated for color-vision deficiency in both modes.
- [`common.js`](common.js): Helpers: chatbot names, number formats, the theme button, the tooltip, legends, safe markdown rendering, and highlighting of words in rendered text.

## Other instructions

Rebuild after editing: `uv run python code/generate_figures/build_pilot_scenarios_explorer.py`.
The JavaScript libraries the template inlines are in [`../vendor/`](../vendor/).
