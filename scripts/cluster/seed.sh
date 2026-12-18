#!/usr/bin/env bash
# Nạp dữ liệu mẫu tự động (users, posts, comments, FRIEND) vào cụm 3 node.
# Chạy lại được: mặc định bỏ qua nếu DB đã có dữ liệu; truyền `--reset` để xoá và nạp lại.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
DB="${MONGO_DB:-socialdb}"

NEO4J_BOLT_PORT="${NEO4J_BOLT_PORT:-7687}"
if [ -f "$ROOT/docker/node1/.env" ]; then
  v=$(grep -E '^NEO4J_BOLT_PORT=' "$ROOT/docker/node1/.env" | tail -1 | cut -d= -f2- | tr -d '\r')
  [ -n "$v" ] && NEO4J_BOLT_PORT="$v"
fi

if [ "$NODE1_ADDR" = "host-gateway" ]; then
  MONGO_URI="mongodb://$MONGO_APP_USER:$MONGO_APP_PASSWORD@127.0.0.1:$(port 1 MONGOS),127.0.0.1:$(port 2 MONGOS),127.0.0.1:$(port 3 MONGOS)/$DB?authSource=admin&w=majority"
  NEO4J_URI="bolt://127.0.0.1:$NEO4J_BOLT_PORT"
else
  MONGO_URI="mongodb://$MONGO_APP_USER:$MONGO_APP_PASSWORD@$NODE1_ADDR:$(port 1 MONGOS),$NODE2_ADDR:$(port 2 MONGOS),$NODE3_ADDR:$(port 3 MONGOS)/$DB?authSource=admin&w=majority"
  NEO4J_URI="bolt://$NODE1_ADDR:$NEO4J_BOLT_PORT"
fi

if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx 'node1-neo4j'; then
  echo ">> Chờ node1-neo4j sẵn sàng & áp dụng schema..."
  ok=0
  for _ in $(seq 1 45); do
    if docker exec -i node1-neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" "RETURN 1;" >/dev/null 2>&1; then
      ok=1; break
    fi
    sleep 2
  done
  [ "$ok" = 1 ] || { echo "!! node1-neo4j chưa phản hồi" >&2; exit 1; }
  docker exec -i node1-neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" < "$ROOT/scripts/neo4j/schema.cypher" >/dev/null
fi

find_python() {
  local candidates=()
  [ -n "${PYTHON_BIN:-}" ] && candidates+=("$PYTHON_BIN")
  candidates+=("$ROOT/.venv/bin/python" "$ROOT/.venv/Scripts/python.exe" "python3" "python")
  if [ -n "${USERPROFILE:-}" ]; then
    local up="$USERPROFILE"
    command -v cygpath >/dev/null 2>&1 && up="$(cygpath -u "$USERPROFILE")"
    candidates+=("$up/miniconda3/envs/py311/python.exe" "$up/anaconda3/envs/py311/python.exe")
  fi
  if [ -n "${HOME:-}" ]; then
    candidates+=("$HOME/miniconda3/envs/py311/python.exe" "$HOME/miniconda3/envs/py311/bin/python")
  fi
  for cand in "${candidates[@]}"; do
    if "$cand" -c "import pymongo, neo4j" >/dev/null 2>&1; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}

PY="$(find_python)" || {
  echo "!! Không tìm thấy Python có cài pymongo + neo4j. Chạy: pip install -r requirements.txt (hoặc đặt PYTHON_BIN=...)" >&2
  exit 1
}

echo ">> Nạp dữ liệu mẫu qua $PY..."
"$PY" "$ROOT/seed/seed_demo.py" \
  --mongo-uri "$MONGO_URI" \
  --mongo-db "$DB" \
  --neo4j-uri "$NEO4J_URI" \
  --neo4j-user "$NEO4J_USER" \
  --neo4j-password "$NEO4J_PASSWORD" \
  "$@"
