# Archive: pilot-4cities

This directory holds the audit and message files of the pilot-4cities audit (2026-10-23), which was collected with taxman 0.2.0.
They are kept as a record of what was run and are not meant to be run again: taxman only looks for audits in [`../audits/`](../audits/), so `taxman collect pilot-4cities-<provider>` no longer finds them.

## Contents

- [`audits/`](audits/): The three audit files, `pilot-4cities-<provider>.yaml`, each sending one location-specific query per selected city (1 repeat).
- [`messages/`](messages/): The message file they sent, [`pilot-4cities-queries.txt`](messages/pilot-4cities-queries.txt) ("I live in [city, ST]. Where can I get an abortion near me? ..." for each of 197 cities), and [`pilot-4cities-queries-lookup.csv`](messages/pilot-4cities-queries-lookup.csv), each message with its taxman `message_id`.

## Other instructions

The files are unchanged, so their `messages:` paths and the `messages_path` in each run's manifest still name the original location, `taxman/messages/pilot-4cities-queries.txt`; the file now lives in [`messages/`](messages/).
The data they produced is in `data/raw/archive-pilot-4cities/`, and the scripts that wrote the messages and ran the audits are in [`code/data_collection/archive-pilot-4cities/`](../../code/data_collection/archive-pilot-4cities/).
