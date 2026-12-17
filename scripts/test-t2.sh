#!/usr/bin/env bash
# T2 — Mỗi replica set (cfgRS, rsA, rsB) có đúng 1 PRIMARY + 2 SECONDARY.
# Lưu toàn bộ rs.status() vào docs/test-log/.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
MODE="${MODE:-dev}"
COMPOSE="docker compose -f docker/compose.${MODE}.yml --env-file ${ENV_FILE:-.env}"
TS=$(date '+%Y%m%d_%H%M%S')
LOG="docs/test-log/T2_rs-status_${TS}.log"
mkdir -p docs/test-log
fail=0
{
  echo "# T2 — rs.status() | $(date '+%F %T %z') | MODE=$MODE"
  for spec in "cfgRS n1-cfg 27019" "rsA n1-rsa 27018" "rsB n1-rsb 27020"; do
    set -- $spec
    echo; echo "## $1 (hỏi qua $2:$3)"
    out=$($COMPOSE exec -T "$2" mongosh --quiet --port "$3" --eval '
      const s = rs.status();
      s.members.forEach(m => print(`  ${m.name.padEnd(14)} ${m.stateStr.padEnd(10)} health=${m.health} optime=${m.optimeDate ? m.optimeDate.toISOString() : "-"}`));
      const p = s.members.filter(m => m.stateStr === "PRIMARY").length;
      const sec = s.members.filter(m => m.stateStr === "SECONDARY").length;
      print(`SUMMARY set=${s.set} primary=${p} secondary=${sec}`);')
    echo "$out"
    if echo "$out" | grep -q "primary=1 secondary=2"; then echo "[OK]   $1: 1 PRIMARY + 2 SECONDARY"
    else echo "[FAIL] $1 không đạt 1 PRIMARY + 2 SECONDARY"; fail=1; fi
  done
  echo
  echo "## rs.status() đầy đủ của rsA (lưu cho báo cáo)"
  $COMPOSE exec -T n1-rsa mongosh --quiet --port 27018 --eval 'printjson(rs.status())'
  echo
  [ $fail -eq 0 ] && echo "KẾT QUẢ T2: ĐẠT" || echo "KẾT QUẢ T2: CHƯA ĐẠT"
} 2>&1 | tee "$LOG"
grep -q "KẾT QUẢ T2: ĐẠT" "$LOG"
