#!/usr/bin/env bash
# Generates JMeter CSV fixtures from the MySQL DB:
#   benchmarks/job_ids.csv       — 100 job UUIDs for Scenario A (/jobs/get)
#   benchmarks/apply_pairs.csv   — 20,000 (member_id,job_id) pairs for Scenario B
#
# Also prints row counts so you can verify the 10k scale target before running.
#
# Usage (from repo root):
#   bash benchmarks/seed-fixtures.sh

set -euo pipefail
BENCH_DIR="$(cd "$(dirname "$0")" && pwd)"

mysql_q() {
  docker compose exec -T mysql mysql -N -s -uroot -proot linkedin_distributed_systems -e "$1"
}

echo "===== DB row counts (need >= 10,000 each per spec) ====="
echo -n "members:    "; mysql_q "SELECT COUNT(*) FROM members;"
echo -n "jobs:       "; mysql_q "SELECT COUNT(*) FROM jobs;"
echo -n "recruiters: "; mysql_q "SELECT COUNT(*) FROM recruiters;"
echo ""

echo "===== Writing $BENCH_DIR/job_ids.csv (100 rows) ====="
mysql_q "SELECT job_id FROM jobs WHERE status = 'open' LIMIT 100;" > "$BENCH_DIR/job_ids.csv"
wc -l "$BENCH_DIR/job_ids.csv"

echo "===== Writing $BENCH_DIR/apply_pairs.csv (20,000 unique pairs) ====="
mysql_q "SELECT CONCAT(m.member_id, ',', j.job_id)
         FROM members m
         CROSS JOIN jobs j
         WHERE j.status = 'open'
         LIMIT 20000;" > "$BENCH_DIR/apply_pairs.csv"
wc -l "$BENCH_DIR/apply_pairs.csv"

echo ""
echo "Done. Fixtures ready for benchmarks/run-all.sh"
