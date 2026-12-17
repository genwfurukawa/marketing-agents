#!/usr/bin/env bash
# Run the buyer-question engine from cron or launchd: ./scripts/run.sh daily|weekly
# Uses your Claude subscription (ANTHROPIC_API_KEY is removed for every Claude call).
set -euo pipefail
cd "$(dirname "$0")/.."
MODE="${1:-daily}"
PY="${PY:-.venv/bin/python}"
echo "[$(date -u +%FT%TZ)] buyer-question-engine $MODE start"
RC=0
"$PY" -m buyer_question_engine "$MODE" || RC=$?
echo "[$(date -u +%FT%TZ)] buyer-question-engine $MODE done rc=$RC"
exit $RC
