#!/usr/bin/env bash
# Run every v6 experiment in order, unattended. A failed step is logged and the next step still runs.
#   bash scripts/run_v6_all.sh [--backend neo4j|memory]
# Output: results_v6/<step>/...   Log: results_v6/run_v6.log   Each step can be rerun alone (see EXPERIMENTS.md, A7).

set -uo pipefail  # no -e: a failed step must not stop the remaining steps

BACKEND="memory"
if [[ "${1:-}" == "--backend" && -n "${2:-}" ]]; then
    BACKEND="$2"
fi

cd "$(dirname "$0")/.." || exit 1

export KGDIET_BACKEND="$BACKEND"
export PYTHONPATH="src"

if [[ "$BACKEND" == "neo4j" ]]; then
    echo "Using Neo4j backend: make sure 'docker compose up -d' and 'poetry run kgdiet neo4j-load' have been run."
fi

mkdir -p results_v6
log="results_v6/run_v6.log"

step() {
    local name="$1"
    shift
    echo "[$(date +%H:%M:%S)] START ${name}" | tee -a "$log"
    "$@" 2>&1 | tee -a "$log"
    local exit_code=${PIPESTATUS[0]}
    echo "[$(date +%H:%M:%S)] END   ${name} (exit ${exit_code})" | tee -a "$log"
}

step "ladder (main table)" poetry run python scripts/run_all.py ladder --profiles profiles/v6 --results results_v6 --jobs 6
step "solvers"             poetry run python scripts/run_all.py solvers --profiles profiles/v6 --results results_v6 --jobs 6
step "sensitivity"         poetry run python scripts/run_all.py sensitivity --profiles profiles/v6 --results results_v6 --jobs 6
step "scale"               poetry run python scripts/run_all.py scale --profiles profiles/v6 --results results_v6 --jobs 6
step "pareto"              poetry run python scripts/run_all.py pareto --profiles profiles/v6 --results results_v6 --jobs 6
step "make figures"        poetry run python scripts/make_figures.py --results results_v6 --output paper/kbs_draft/figures
step "make tables"         poetry run python paper/kbs_draft/tools/make_tables.py --results results_v6 --output paper/kbs_draft/tables

echo "[$(date +%H:%M:%S)] ALL DONE" | tee -a "$log"
