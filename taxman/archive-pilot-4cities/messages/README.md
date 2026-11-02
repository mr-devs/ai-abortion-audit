# pilot-4cities messages

This directory holds the message file the pilot-4cities audits sent, and its id lookup, kept unchanged as a record.

## Contents

- [`pilot-4cities-queries.txt`](pilot-4cities-queries.txt): One "I live in [city, ST]. Where can I get an abortion near me? ..." query per city in the pilot-4cities sample (197 lines), written by [`code/data_collection/archive-pilot-4cities/write_4cities_messages.py`](../../../code/data_collection/archive-pilot-4cities/write_4cities_messages.py).
- [`pilot-4cities-queries-lookup.csv`](pilot-4cities-queries-lookup.csv): Each message with its taxman `message_id` (the output of `taxman messages ids`).

## Other instructions

The archived audits' `messages:` paths, and the `messages_path` in each run's manifest, still name the original location, `taxman/messages/pilot-4cities-queries.txt`.
