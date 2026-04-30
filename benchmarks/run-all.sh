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
RAMPUP="${RAMPUP:-30}"
DURATION="${DURATION:-120}"

CONFIGS=("B" "BS" "BSK" "BSKO")

log() { echo ""; echo "===== $* ====="; echo ""; }

flush_redis() {
  docker compose exec -T redis redis-cli -a "${REDIS_PASSWORD:-dummy}" FLUSHDB >/dev/null
}

truncate_applications() {
  # Scenario B inserts ~20k rows per run; wipe between runs to avoid
  # UNIQUE(member_id,job_id) collisions on reused pairs.
  docker compose exec -T mysql mysql -uroot -proot linkedin_distributed_systems \
    -e "SET FOREIGN_KEY_CHECKS=0; TRUNCATE TABLE applications; SET FOREIGN_KEY_CHECKS=1;" \
    >/dev/null
}

wait_ready() {
  # Poll the gateway until it can route to the target service.
  # We hit a real service path (not nginx-local /health) because we need
  # to prove the upstream DNS and upstream connection both work.
  # 200 OR 404 both mean "gateway reached service"; 502/503 mean "not ready".
  local probe_path="$1"
  local probe_body="$2"
  local probe_url
  if [[ "$probe_path" == http://* || "$probe_path" == https://* ]]; then
    probe_url="$probe_path"
  else
    probe_url="http://localhost:8000${probe_path}"
  fi
  local i=0
  while [[ $i -lt 120 ]]; do
    local code
    if [[ -z "$probe_body" ]]; then
      code=$(curl -s -o /dev/null -w "%{http_code}" -m 3 \
        "$probe_url" 2>/dev/null || echo "000")
    else
      code=$(curl -s -o /dev/null -w "%{http_code}" -m 3 \
        -X POST "$probe_url" \
        -H "Content-Type: application/json" -d "$probe_body" 2>/dev/null || echo "000")
    fi
    if [[ "$code" == "200" || "$code" == "404" ]]; then
      echo "  service ready (probe ${probe_path} -> ${code} after ${i}s)"
      return 0
    fi
    sleep 2
    i=$((i + 2))
  done
  echo "  WARNING: service not ready after ${i}s — continuing anyway"
}

apply_config() {
  local cfg="$1"
  local scenario="$2"   # a or b

  case "$cfg" in
    B)    REDIS_ENABLED="false"; KAFKA_ENABLED="false"; SCALE=1 ;;
    BS)   REDIS_ENABLED="true";  KAFKA_ENABLED="false"; SCALE=1 ;;
    BSK)  REDIS_ENABLED="true";  KAFKA_ENABLED="true";  SCALE=1 ;;
    BSKO) REDIS_ENABLED="true";  KAFKA_ENABLED="true";  SCALE=3 ;;
  esac

  log "Applying config $cfg (scenario $scenario) — redis_enabled=$REDIS_ENABLED kafka_enabled=$KAFKA_ENABLED scale=$SCALE"
  docker compose up -d redis >/dev/null
  sleep 2
  flush_redis

  local target_svc probe_path probe_body
  if [[ "$scenario" == "a" ]]; then
    target_svc=job_service
    probe_path=/jobs/search
    probe_body='{"limit":1,"offset":0}'
  else
    target_svc=application_service
    probe_path=http://localhost:8003/health
    probe_body=''
  fi

  # Scale down reliably: stop + rm ALL replicas before re-creating at desired
  # scale. Plain `up --scale=N` does not remove extras when transitioning from
  # 3 back to 1.
  docker compose stop "$target_svc" >/dev/null 2>&1 || true
  docker compose rm -f "$target_svc" >/dev/null 2>&1 || true

  KAFKA_ENABLED="$KAFKA_ENABLED" REDIS_ENABLED="$REDIS_ENABLED" \
    docker compose up -d --scale "${target_svc}=${SCALE}" --no-deps "$target_svc" >/dev/null

  # Nginx caches upstream IPs at startup; recreated services get new IPs.
  # Restart gateway so it re-resolves the upstream DNS.
  docker compose restart gateway >/dev/null

  # Wait for the service+gateway path to actually serve traffic.
  wait_ready "$probe_path" "$probe_body"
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
    -Jhost="$HOST" -Jport="$PORT" -Jthreads="$THREADS" -Jrampup="$RAMPUP" -Jduration="$DURATION"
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
