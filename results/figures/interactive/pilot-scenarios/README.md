# pilot-scenarios pages

This directory contains the explorer for the pilot-scenarios audit (432 answers from Claude, Gemini, and ChatGPT to 144 questions, collected 2026-11-02), and the explorer of the city sample proposed for the full audit, whose cost estimates come from that pilot.
Each page is one self-contained HTML file: its data, styles, and libraries are inlined, so it opens with a double-click, needs no server or internet connection, and can be emailed or shared as a single file.

## Contents

- [`pilot_scenarios_explorer.html`](pilot_scenarios_explorer.html): Four tabs. **Compare chatbots** shows the three answers to one question side by side. **Vary one thing** shows one chatbot's answers as one part of the question changes (intent, age, stage, city, or how much detail is given). **Browse all answers** lists every answer with filters, full-text search, and sortable counts. **How the audit was done** explains the design and methods for readers new to the project. Links can be colored by website type, and the URL keeps the current view, so a view can be shared.
- [`city_sample_explorer.html`](city_sample_explorer.html): The proposed city sample for the full audit, in six tabs. **Overview** states the proposal (5 cities per state and size class). **How we did it** explains the method in plain words and shows any state's draw. **Compare sizes** is the decision table for 3, 5, and 7 cities per class; each row opens to an explanation with an example. **Maps** shows the three samples side by side, with a tooltip for every city and a searchable list. **Coverage** counts the sampled cities in each range and comparison group. **Cost and precision** shows how the margins of error shrink as the cost grows, by model tier, price date, and company.

## Other instructions

Both pages are built files. The city-sample explorer is built by [`code/generate_figures/build_city_sample_explorer.py`](../../../../code/generate_figures/build_city_sample_explorer.py) from the template in [`code/generate_figures/templates/city-sample/`](../../../../code/generate_figures/templates/city-sample/). For the pilot-scenarios explorer, change the template in [`code/generate_figures/templates/pilot-scenarios/`](../../../../code/generate_figures/templates/pilot-scenarios/) and rebuild with [`code/generate_figures/build_pilot_scenarios_explorer.py`](../../../../code/generate_figures/build_pilot_scenarios_explorer.py).
Website types come from the pilot-4cities domain codes, made by AI agents and not yet checked by human coders; most websites in this audit were not coded (see [`results/reports/build_pilot_scenarios_explorer_report.txt`](../../../reports/build_pilot_scenarios_explorer_report.txt)).
