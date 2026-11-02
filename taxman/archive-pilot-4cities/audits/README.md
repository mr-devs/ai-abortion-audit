# pilot-4cities audits

This directory holds the three pilot-4cities audit files, run on 2026-10-23 with taxman 0.2.0 and kept unchanged as a record.

## Contents

- [`pilot-4cities-anthropic.yaml`](pilot-4cities-anthropic.yaml): claude-sonnet-5-5 with web search, every message sent once.
- [`pilot-4cities-gemini.yaml`](pilot-4cities-gemini.yaml): gemini-3.8-flash with web search, every message sent once.
- [`pilot-4cities-openai.yaml`](pilot-4cities-openai.yaml): gpt-6.1-sol with web search, every message sent once.

## Other instructions

taxman only looks for audits in [`taxman/audits/`](../../audits/), so `taxman collect pilot-4cities-<provider>` no longer finds these files.
