# Messages

This directory contains the messages the taxman audits send, one message per line, and a lookup table of each message's design variables.
taxman gives each message an id that is a UUID5 of its text, so the same text has the same id in every file and run.

## Contents

- [`pilot-scenarios-queries.txt`](pilot-scenarios-queries.txt): The 144 pilot-scenarios queries, crossing three pregnancy intents with location, age, and stage of pregnancy.
- [`pilot-scenarios-queries-lookup.csv`](pilot-scenarios-queries-lookup.csv): Each pilot-scenarios message with its `message_id` and design variables.
- [`pilot-costs-queries.txt`](pilot-costs-queries.txt): The 12 pilot-costs queries: two for each pilot condition, with one large and one small city where a city is named.
- [`pilot-costs-queries-lookup.csv`](pilot-costs-queries-lookup.csv): Each pilot-costs message with its `message_id`, design variables, `city_size`, and whether pilot-scenarios sent the same message.

## Other instructions

Do not edit these files by hand.
They are written by [`write_pilot_scenarios_messages.py`](../../code/data_collection/write_pilot_scenarios_messages.py) and [`write_pilot_costs_messages.py`](../../code/data_collection/write_pilot_costs_messages.py), whose headers define every lookup column.
