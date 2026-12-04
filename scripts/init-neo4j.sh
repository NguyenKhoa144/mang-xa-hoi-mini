#!/usr/bin/env bash
# GĐ2 — Neo4j: tạo constraint unique User.userId, nạp đồ thị mẫu 6 node và kiểm tra.
#   bash scripts/init-neo4j.sh            # schema + đồ thị mẫu + log
#   KEEP_SAMPLE=1 bash scripts/init-neo4j.sh   # giữ lại 6 node mẫu (mặc định xoá sau khi kiểm tra)
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
MODE="${MODE:-dev}"
ENV_FILE="${ENV_FILE:-.env}"
# file .env do người dùng tạo, shellcheck không đọc trước được
# shellcheck disable=SC1090,SC1091
[ -f "$ENV_FILE" ] && { set -a; . "$ENV_FILE"; set +a; }
COMPOSE="docker compose -f docker/compose.${MODE}.yml --env-file $ENV_FILE"
CS() { $COMPOSE exec -T neo4j cypher-shell -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-doi_mat_khau_nay}" "$@"; }

for _ in $(seq 1 60); do CS "RETURN 1;" >/dev/null 2>&1 && break; sleep 2; done
LOG="docs/test-log/GD2_neo4j_$(date '+%Y%m%d_%H%M%S').log"; mkdir -p docs/test-log
fail=0
{
  echo "# GĐ2 — Neo4j | $(date '+%F %T %z') | MODE=$MODE"
  CS "CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition;"
  echo; echo "## Tạo constraint"
  CS < scripts/neo4j/schema.cypher
  CS "SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties;"
  echo; echo "## Đồ thị mẫu 6 node"
  out=$(CS --format plain < scripts/neo4j/sample_graph.cypher); echo "$out"
  echo "$out" | grep -q '\[900002, 900003\]\|\[900003, 900002\]' && echo "[OK]   bạn của 900001 đúng" || { echo "[FAIL] bạn của 900001"; fail=1; }
  echo "$out" | grep -q '"goi_y_cho_1", 900004, 1' && echo "$out" | grep -q '"goi_y_cho_1", 900005, 1' \
    && echo "[OK]   gợi ý bạn cho 900001 đúng (900004, 900005)" || { echo "[FAIL] gợi ý bạn"; fail=1; }
  echo "$out" | grep -q '\[900001, 900002, 900004, 900006\], 3' && echo "[OK]   đường ngắn nhất 1->6 dài 3" || { echo "[FAIL] shortestPath"; fail=1; }
  n=$(CS --format plain "MATCH (u:User) WHERE u.userId >= 900001 AND u.userId <= 900006 RETURN count(u);" | tail -1)
  r=$(CS --format plain "MATCH (:User)-[f:FRIEND]->(:User) WHERE startNode(f).userId >= 900001 AND startNode(f).userId <= 900006 RETURN count(f);" | tail -1)
  echo "       node=$n, cạnh FRIEND=$r (mong đợi 6, 6)"; [ "$n" = 6 ] && [ "$r" = 6 ] || fail=1
  echo; echo "## Thử chèn trùng userId (phải bị từ chối)"
  dup=$(CS "CREATE (:User {userId: 900001});" 2>&1); echo "       $dup"
  if echo "$dup" | grep -qi "already exists"; then echo "[OK]   constraint chặn trùng userId"; else echo "[FAIL] constraint không chặn"; fail=1; fi
  if [ "${KEEP_SAMPLE:-0}" != 1 ]; then
    CS "MATCH (u:User) WHERE u.userId >= 900001 AND u.userId <= 900006 DETACH DELETE u;" && echo "       đã xoá đồ thị mẫu"
  fi
  [ $fail -eq 0 ] && echo "KẾT QUẢ GĐ2 (Neo4j): ĐẠT" || echo "KẾT QUẢ GĐ2 (Neo4j): CHƯA ĐẠT"
} 2>&1 | tee "$LOG"
grep -q "ĐẠT$" "$LOG" && ! grep -q "CHƯA ĐẠT" "$LOG"
