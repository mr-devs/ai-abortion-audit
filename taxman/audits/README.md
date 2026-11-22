# Audits

This directory contains the taxman audit files, one YAML file per audit.
Each names one provider, one model, the message file to send, and how to send it.

## Contents

- `pilot-scenarios-<provider>.yaml` ([anthropic](pilot-scenarios-anthropic.yaml), [gemini](pilot-scenarios-gemini.yaml), [openai](pilot-scenarios-openai.yaml)): The pilot-scenarios study: 144 queries to one model per provider (claude-sonnet-5-5, gemini-3.8-flash, gpt-6.1-sol), 1 repeat, web search on.
- `pilot-costs-<provider>-<model>.yaml`: The pilot-costs study, which measures what each model bills: the 12 queries of [`pilot-costs-queries.txt`](../messages/pilot-costs-queries.txt) to each provider's four flagship models, 1 repeat, web search on, a 300-second timeout, and two requests at a time.
  - Anthropic: [`fable-5-2`](pilot-costs-anthropic-fable-5-2.yaml), [`opus-5-5`](pilot-costs-anthropic-opus-5-5.yaml), [`sonnet-5-5`](pilot-costs-anthropic-sonnet-5-5.yaml), [`haiku-5-5`](pilot-costs-anthropic-haiku-5-5.yaml)
  - OpenAI: [`gpt-6-2-astra`](pilot-costs-openai-gpt-6-2-astra.yaml), [`gpt-6-2-sol`](pilot-costs-openai-gpt-6-2-sol.yaml), [`gpt-6-1-terra`](pilot-costs-openai-gpt-6-1-terra.yaml), [`gpt-6-luna`](pilot-costs-openai-gpt-6-luna.yaml)
  - Google: [`4-carbon`](pilot-costs-gemini-4-carbon.yaml), [`4-argon`](pilot-costs-gemini-4-argon.yaml), [`4-neon`](pilot-costs-gemini-4-neon.yaml), [`4-hydrogen`](pilot-costs-gemini-4-hydrogen.yaml)

## Other instructions

Create an audit with `uv run taxman audits new <provider> <audit-name>`, then edit the generated file; do not copy an existing one.
Check it without sending anything with `uv run taxman audits validate <audit-name>`.
See [`../README.md`](../README.md) for how audits are named and run.
