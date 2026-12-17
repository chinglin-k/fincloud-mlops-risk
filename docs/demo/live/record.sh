#!/usr/bin/env bash
# Scripted, real terminal session for the live demo recording.
# Every command below really runs; the script only types it out at a readable pace.
# Usage (from the repository root, inside the venv):
#   asciinema rec --cols 140 --rows 46 -c "bash docs/demo/live/record.sh" /tmp/live.cast
set -u
MARKS=${MARKS:-/tmp/live_marks.txt}
: > "$MARKS"
T0=$(date +%s.%N)
PROMPT=$'\e[1;32mfincloud@demo\e[0m:\e[1;34m~/fincloud-mlops-risk\e[0m$ '

mark() { echo "$(echo "$(date +%s.%N) - $T0" | bc) $1" >> "$MARKS"; }
type_cmd() {
  printf '%s' "$PROMPT"
  local s="$1" i
  for ((i = 0; i < ${#s}; i++)); do printf '%s' "${s:i:1}"; sleep 0.035; done
  sleep 0.4; printf '\n'
}
run() { type_cmd "$1"; eval "$1"; sleep "${2:-2}"; }

clear
mark intro; sleep 4
mark commit
run "git log -1 --format='%h %s'" 3
mark tests
run "python -m pytest -q" 3
mark train
run "make -s clean | jq -c '{rows, duplicates, missing_values, default_rate}'" 1
run "make -s train > /dev/null" 0.5
run "jq -r 'to_entries[] | select(.value | type == \"object\") | \"\(.key)\tAUC \(.value.auc)\tKS \(.value.ks)\tF1 \(.value.f1)\"' reports/metrics.json | column -t" 5
mark drift
run "make -s drift | jq -c '{retrain, status: ([.status[]] | unique)}'" 4
mark fairness
run "make -s fairness" 4
mark promote
run "make -s promote" 1
run "jq -r '.gates[] | \"\(.gate)\t\(.passed)\"' reports/promotion.json | column -t" 6
clear
mark score
run "python src/local_demo.py --model lgbm --officer-decision DECLINE --reason 'recent late payments'" 9
clear
mark cloud
run "sed -n '3,5p' docs/final/evidence/cloud_evidence_20261205T141117Z.md" 1
run "grep -m 5 -E '\"(model_type|pd|recommendation|final_decision|review_status)\"' docs/final/evidence/cloud_evidence_20261205T141117Z.md" 7
mark end
