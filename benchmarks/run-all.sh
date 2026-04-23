#!/usr/bin/env bash
# Runs the full B / B+S / B+S+K / B+S+K+O matrix across Scenario A (read) and
# Scenario B (write). 8 JMeter sessions total, ~10 min each.
#
# Usage (from repo root):
#   bash benchmarks/run-all.sh
#
# Requires:
#   - docker compose stack up (mysql, redis, kafka, gateway, job_service,
#     application_service, application_worker) — bring up separately
#   - jmeter on PATH
#   - benchmarks/job_ids.csv and benchmarks/apply_pairs.csv already seeded
#     (see benchmarks/seed-fixtures.sh)

set -euo pipefail

BENCH_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$BENCH_DIR"

HOST="${HOST:-localhost}"
PORT="${PORT:-8000}"     # nginx gateway
THREADS="${THREADS:-100}"
DURATION="${DURATION:-60}"

CONFIGS=("B" "BS" "BSK" "BSKO")

log() { echo ""; echo "===== $* ====="; echo ""; }

flush_redis() {
  docker compose exec -T redis redis-cli FLUSHDB >/dev/null
}

truncate_applications() {
  # Scenario B inserts ~20k rows per run; wipe between runs to avoid
  # UNIQUE(member_id,job_id) collisions on reused pairs.
  docker compose exec -T mysql mysql -uroot -proot linkedin_distributed_systems \
    -e "SET FOREIGN_KEY_CHECKS=0; TRUNCATE TABLE applications; SET FOREIGN_KEY_CHECKS=1;" \
    >/dev/null
}

apply_config() {
  local cfg="$1"
  local scenario="$2"   # a or b

  case "$cfg" in
    B)    REDIS=off; KAFKA=off; SCALE=1 ;;
    BS)   REDIS=on;  KAFKA=off; SCALE=1 ;;
    BSK)  REDIS=on;  KAFKA=on;  SCALE=1 ;;
    BSKO) REDIS=on;  KAFKA=on;  SCALE=3 ;;
  esac

  log "Applying config $cfg (scenario $scenario) — redis=$REDIS kafka=$KAFKA scale=$SCALE"

  # Redis
  if [[ "$REDIS" == "on" ]]; then
    docker compose up -d redis >/dev/null
    sleep 2
    flush_redis
  else
    docker compose stop redis >/dev/null
  fi

  # Kafka toggle + service scale
  # KAFKA_ENABLED is read by the application service at startup, so restart
  # the target service(s) with the right env.
  local target_svc
  if [[ "$scenario" == "a" ]]; then
    target_svc=job_service
  else
    target_svc=application_service
  fi

  KAFKA_ENABLED="$KAFKA" docker compose up -d --scale "${target_svc}=${SCALE}" \
    --force-recreate --no-deps "$target_svc" >/dev/null
  sleep 5
}

run_scenario() {
  local scenario="$1"
  local cfg="$2"
  local plan="scenario-${scenario}.jmx"
  local out_jtl="results-${scenario}-${cfg}.jtl"
  local out_report="report-${scenario}-${cfg}"

  rm -rf "$out_report" "$out_jtl"

  if [[ "$scenario" == "b" ]]; then
    truncate_applications
  fi

  log "Running scenario $scenario / $cfg"
  jmeter -n -t "$plan" -l "$out_jtl" -e -o "$out_report" \
    -Jhost="$HOST" -Jport="$PORT" -Jthreads="$THREADS" -Jduration="$DURATION"
}

main() {
  log "Full benchmark matrix — 2 scenarios × 4 configs = 8 runs"

  for cfg in "${CONFIGS[@]}"; do
    apply_config "$cfg" a
    run_scenario a "$cfg"
  done

  for cfg in "${CONFIGS[@]}"; do
    apply_config "$cfg" b
    run_scenario b "$cfg"
  done

  log "All 8 runs complete. Generate charts: python benchmarks/plot.py"
}

main "$@"
