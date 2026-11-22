#!/usr/bin/env bash
#
# Purpose:
#     Run the twelve pilot-costs audits with taxman, then resolve the Gemini
#     citation links, so all data collection for this audit happens at once.
#
# Notes:
#     - The pilot-costs audit measures what each model bills for the queries
#       of the full audit. There is one audit per model: the four models of
#       each provider's flagship lineup (Top, Second, Third, and Entry; see
#       data/external/model_info/), listed in AUDITS.
#     - The twelve audits run in parallel; `wait` holds the script until all
#       twelve finish. Each audit sends two requests at a time
#       (max_concurrency: 2), so a provider's key sees at most eight at once.
#     - Each attempt may take up to 300 seconds (timeout_s), longer than in
#       pilot-scenarios, as the top models are slower. A provider bills an
#       attempt that times out, but taxman records the usage only of the
#       attempt that returns, so a retried response under-reports its cost;
#       the analysis should flag responses with more than one attempt.
#     - Each audit sends every message in
#       taxman/messages/pilot-costs-queries.txt once (repeats: 1): 12 messages
#       per model, 144 requests in all. Write that file first with
#       code/data_collection/write_pilot_costs_messages.py.
#     - Each collect's console output (log path, ok/error counts, any error
#       message) goes to its own file under data/logs/run_pilot_costs_audits/
#       and is printed once all twelve finish. Twelve progress bars in one
#       terminal would overwrite each other, and taxman leaves the bar out when
#       its output is not a terminal. To watch a run's progress, follow its
#       taxman log (`tail -f data/logs/taxman/<audit>/<run_id>.log`).
#     - Re-running this script is safe: taxman 0.2.0 finishes each audit's
#       latest run, sending only the responses that are missing or failed, and
#       sends nothing for an audit whose run is complete. resolve_gemini_urls.py
#       likewise skips responses already resolved.
#     - taxman handles everything else: each run writes its own responses,
#       manifest, and log.
#     - Exit status: the script exits 1, naming the audits, if any collect
#       exited non-zero. taxman does so when it cannot run an audit at all (e.g.
#       a missing API key or an invalid audit file) or when a run has no
#       successful response. Individual failed requests do not count: they
#       appear in each audit's "ok, error" counts, and re-running the script
#       retries them. The Gemini resolver runs either way; it only touches
#       Gemini runs that exist.
#
# Input:
#     - taxman/audits/pilot-costs-<provider>-<model>.yaml: the twelve audit files.
#     - The API keys named in each audit's `api_key_env` must be set.
#
#     Usage (from anywhere):
#         bash code/data_collection/run_pilot_costs_audits.sh
#
# Output:
#     - data/raw/audits/<audit>/<run_id>/: responses.jsonl and manifest.json;
#       the Gemini run directories also get resolved_urls.jsonl.
#     - data/logs/taxman/<audit>/<run_id>.log: each run's log.
#     - data/logs/run_pilot_costs_audits/<yyyymmddThhmmss>-<audit>.txt: each
#       collect's console output.
#     - data/logs/resolve_gemini_urls/<yyyy-mm-dd>.log: the resolver's log.
#
# Author: Matthew DeVerna

# Run from the project root (two levels up), where taxman.yaml lives.
cd "$(dirname "$0")/../.." || exit 1

CONSOLE_DIR="data/logs/run_pilot_costs_audits"
# One audit per model: each provider's four flagship models, top to entry.
AUDITS=(
    pilot-costs-anthropic-fable-5-2
    pilot-costs-anthropic-opus-5-5
    pilot-costs-anthropic-sonnet-5-5
    pilot-costs-anthropic-haiku-5-5
    pilot-costs-openai-gpt-6-2-astra
    pilot-costs-openai-gpt-6-2-sol
    pilot-costs-openai-gpt-6-1-terra
    pilot-costs-openai-gpt-6-luna
    pilot-costs-gemini-4-carbon
    pilot-costs-gemini-4-argon
    pilot-costs-gemini-4-neon
    pilot-costs-gemini-4-hydrogen
)
STARTED="$(date +%Y%m%dT%H%M%S)"
mkdir -p "${CONSOLE_DIR}"

echo ""
echo "--- Starting pilot-costs audits ---"
echo ""

pids=()
for audit in "${AUDITS[@]}"; do
    uv run taxman collect "${audit}" > "${CONSOLE_DIR}/${STARTED}-${audit}.txt" 2>&1 &
    pids+=($!)
    echo "Started ${audit} ..."
done

# Wait for each collect by its process id, so each one's exit status is kept.
failed=()
for i in "${!AUDITS[@]}"; do
    wait "${pids[$i]}" || failed+=("${AUDITS[$i]}")
done
echo ""

for audit in "${AUDITS[@]}"; do
    echo "=== ${audit} ==="
    cat "${CONSOLE_DIR}/${STARTED}-${audit}.txt"
    echo ""
done
echo "--- Finished pilot-costs audits ---"
echo ""

echo "--- Resolving Gemini citation links ---"
uv run python code/data_collection/resolve_gemini_urls.py --audit-prefix pilot-costs-
echo "--- Finished resolving Gemini citation links ---"
echo ""

if [ "${#failed[@]}" -gt 0 ]; then
    echo "FAILED: ${failed[*]} (see the console output above)"
    exit 1
fi
