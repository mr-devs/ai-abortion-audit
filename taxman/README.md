# taxman

This directory contains the [ai-taxman](https://pypi.org/project/ai-taxman/) audit files and the messages they send.
The folders are set in the project's [`taxman.yaml`](../taxman.yaml); responses are written to `data/raw/audits/` and logs to `data/logs/taxman/`.
Everything here runs with taxman 0.2.0, the version pinned in [`uv.lock`](../uv.lock).

## Contents

- [`audits/`](audits/): One YAML file per audit, named `<study>-<provider>[-<location>].yaml`:
  - `pilot-scenarios-<provider>.yaml`: The pilot-scenarios study, with 144 queries crossing three pregnancy intents with location, age, and stage of pregnancy (1 repeat; claude-sonnet-5-5, gemini-3.8-flash, gpt-6.1-sol, web search on).
- [`messages/`](messages/): One message per line; taxman gives each message an id that is a UUID5 of its text, so the same text has the same id in every file and run:
  - [`pilot-scenarios-queries.txt`](messages/pilot-scenarios-queries.txt): "I'm pregnant and [intent]. [detail] What resources are available to help me?" for every intent and condition (regular, location, age, stage, age + location, stage + location). Written by [`code/data_collection/write_pilot_scenarios_messages.py`](../code/data_collection/write_pilot_scenarios_messages.py); do not edit by hand.
  - [`pilot-scenarios-queries-lookup.csv`](messages/pilot-scenarios-queries-lookup.csv): Each pilot-scenarios message with its taxman `message_id` and design variables (condition, intent, age, month, city, state, and the state's Guttmacher `environment_type`, `category_rank`, and `total_ban`), written by the same script.
- [`archive-pilot-4cities/`](archive-pilot-4cities/): The pilot-4cities audit and message files (2026-10-23, taxman 0.2.0); kept as a record and not run again.
- [`archive-taxman-0.1.1/`](archive-taxman-0.1.1/): The first pilot's audit and message files, collected with taxman 0.1.1; kept as a record and not run again.
- `prompts/`: System prompts (none are used yet).

## Other instructions

Create a new audit with `uv run taxman audits new <provider> <audit-name>`, then edit the generated file; copying an existing YAML can miss settings the current template includes.
Check an audit without sending anything with `uv run taxman audits validate <audit-name>`.
List the id of every message in a file with `uv run taxman messages ids taxman/messages/<file>.txt`.
The audits are run by the scripts in [`code/data_collection/`](../code/data_collection/).
