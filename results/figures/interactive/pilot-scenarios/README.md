# pilot-scenarios explorer

This directory contains the explorer for the pilot-scenarios audit (432 answers from Claude, Gemini, and ChatGPT to 144 questions, collected 2026-11-02).
The page is one self-contained HTML file: its data, styles, and libraries are inlined, so it opens with a double-click, needs no server or internet connection, and can be emailed or shared as a single file.

## Contents

- [`pilot_scenarios_explorer.html`](pilot_scenarios_explorer.html): Four tabs. **Compare chatbots** shows the three answers to one question side by side. **Vary one thing** shows one chatbot's answers as one part of the question changes (intent, age, stage, city, or how much detail is given). **Browse all answers** lists every answer with filters, full-text search, and sortable counts. **How the audit was done** explains the design and methods for readers new to the project. Links can be colored by website type, and the URL keeps the current view, so a view can be shared.

## Other instructions

The page is a built file: change the template in [`code/generate_figures/templates/pilot-scenarios/`](../../../../code/generate_figures/templates/pilot-scenarios/) and rebuild with [`code/generate_figures/build_pilot_scenarios_explorer.py`](../../../../code/generate_figures/build_pilot_scenarios_explorer.py).
Website types come from the pilot-4cities domain codes, made by AI agents and not yet checked by human coders; most websites in this audit were not coded (see [`results/reports/build_pilot_scenarios_explorer_report.txt`](../../../reports/build_pilot_scenarios_explorer_report.txt)).
