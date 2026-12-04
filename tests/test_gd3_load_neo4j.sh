#!/usr/bin/env bash
# Kiểm thử GĐ3: nạp 2 lần liên tiếp, số User/FRIEND phải giữ nguyên (MERGE chạy lại được).
# Yêu cầu: cụm dev + neo4j đang chạy; pip install -r requirements.txt
# Dữ liệu kiểm thử ghi vào DB riêng socialdb_test (không đụng socialdb) và xoá Neo4j trước khi chạy.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# file .env do người dùng tạo, shellcheck không đọc trước được
# shellcheck disable=SC1090,SC1091
set -a; [ -f .env ] && . ./.env; set +a
export MONGO_DB=socialdb_test
N_USERS="${N_USERS:-5000}"; N_PAIRS="${N_PAIRS:-25000}"
TMP=$(mktemp -d); CSV="$TMP/friendships.csv"
LOG="docs/test-log/GD3_load_neo4j_$(date '+%Y%m%d_%H%M%S').log"; mkdir -p docs/test-log
CS() { docker compose -f docker/compose.dev.yml --env-file .env exec -T neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" --format plain "$@"; }
{
  echo "# GĐ3 — load_neo4j.py | $(date '+%F %T %z') | $N_USERS user, $N_PAIRS cặp"
  CS "MATCH (n) DETACH DELETE n;" >/dev/null && echo "Đã làm rỗng Neo4j (dữ liệu kiểm thử)"
  python3 tests/gen_fixture.py "$N_USERS" "$N_PAIRS" "$CSV"
  echo; echo "## Lần nạp 1"; python3 seed/load_neo4j.py --friends-csv "$CSV" --batch 5000
  c1=$(CS "MATCH (u:User) WITH count(u) AS u MATCH ()-[f:FRIEND]->() RETURN u, count(f);" | tail -1)
  echo; echo "## Lần nạp 2 (chạy lại)"; python3 seed/load_neo4j.py --friends-csv "$CSV" --batch 5000
  c2=$(CS "MATCH (u:User) WITH count(u) AS u MATCH ()-[f:FRIEND]->() RETURN u, count(f);" | tail -1)
  echo; echo "Sau lần 1: $c1 | sau lần 2: $c2 | mong đợi: $N_USERS, $N_PAIRS"
  dup=$(CS "MATCH (a:User)-[f:FRIEND]-(b:User) WHERE id(a) < id(b) WITH a,b,count(f) AS c WHERE c > 1 RETURN count(*);" | tail -1)
  self=$(CS "MATCH (a:User)-[f:FRIEND]-(a) RETURN count(f);" | tail -1)
  echo "Cặp có >1 cạnh: $dup | cạnh tự nối: $self"
  if [ "$c1" = "$N_USERS, $N_PAIRS" ] && [ "$c2" = "$c1" ] && [ "$dup" = 0 ] && [ "$self" = 0 ]; then
    echo "KẾT QUẢ GĐ3: ĐẠT"; else echo "KẾT QUẢ GĐ3: CHƯA ĐẠT"; fi
  CS "MATCH (n) DETACH DELETE n;" >/dev/null
  docker compose -f docker/compose.dev.yml --env-file .env exec -T n1-mongos mongosh --quiet --eval 'db.getSiblingDB("socialdb_test").dropDatabase()' >/dev/null
  echo "Đã dọn dữ liệu kiểm thử (Neo4j, socialdb_test)"
} 2>&1 | tee "$LOG"
rm -rf "$TMP"
grep -q "KẾT QUẢ GĐ3: ĐẠT" "$LOG"
