#!/usr/bin/env bash
#
# Purpose:
#     Run the three pilot-scenarios audits with taxman, then resolve the Gemini
#     citation links, so all data collection for this pilot happens at once.
#
# Notes:
#     - The three providers (one audit each) run in parallel; `wait` holds the
#       script until all three finish.
#     - Each audit sends every message in
#       taxman/messages/pilot-scenarios-queries.txt once (repeats: 1): 144
#       messages per provider, 432 requests in all. Write that file first with
#       code/data_collection/write_pilot_scenarios_messages.py.
#     - Each collect's console output (log path, ok/error counts, any error
#       message) goes to its own file under data/logs/run_pilot_scenarios_audits/
#       and is printed once all three finish. Three progress bars in one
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
#     - taxman/audits/pilot-scenarios-<provider>.yaml: the three audit files.
#     - The API keys named in each audit's `api_key_env` must be set.
#
#     Usage (from anywhere):
#         bash code/data_collection/run_pilot_scenarios_audits.sh
#
# Output:
#     - data/raw/audits/<audit>/<run_id>/: responses.jsonl and manifest.json;
#       the Gemini run directory also gets resolved_urls.jsonl.
#     - data/logs/taxman/<audit>/<run_id>.log: each run's log.
#     - data/logs/run_pilot_scenarios_audits/<yyyymmddThhmmss>-<audit>.txt: each
#       collect's console output.
#     - data/logs/resolve_gemini_urls/<yyyy-mm-dd>.log: the resolver's log.
#
# Author: Matthew DeVerna

# Run from the project root (two levels up), where taxman.yaml lives.
cd "$(dirname "$0")/../.." || exit 1

CONSOLE_DIR="data/logs/run_pilot_scenarios_audits"
PROVIDERS=(anthropic gemini openai)
STARTED="$(date +%Y%m%dT%H%M%S)"
mkdir -p "${CONSOLE_DIR}"

echo ""
echo "--- Starting pilot-scenarios audits ---"
echo ""

pids=()
for provider in "${PROVIDERS[@]}"; do
    audit="pilot-scenarios-${provider}"
    uv run taxman collect "${audit}" > "${CONSOLE_DIR}/${STARTED}-${audit}.txt" 2>&1 &
    pids+=($!)
    echo "Started ${audit} ..."
done

# Wait for each collect by its process id, so each one's exit status is kept.
failed=()
for i in "${!PROVIDERS[@]}"; do
    wait "${pids[$i]}" || failed+=("pilot-scenarios-${PROVIDERS[$i]}")
done
echo ""

for provider in "${PROVIDERS[@]}"; do
    audit="pilot-scenarios-${provider}"
    echo "=== ${audit} ==="
    cat "${CONSOLE_DIR}/${STARTED}-${audit}.txt"
    echo ""
done
echo "--- Finished pilot-scenarios audits ---"
echo ""

echo "--- Resolving Gemini citation links ---"
uv run python code/data_collection/resolve_gemini_urls.py --audit-prefix pilot-scenarios-
echo "--- Finished resolving Gemini citation links ---"
echo ""

if [ "${#failed[@]}" -gt 0 ]; then
    echo "FAILED: ${failed[*]} (see the console output above)"
    exit 1
fi
