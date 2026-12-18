#!/usr/bin/env bash
# Bật các container của 1 máy.  bash scripts/cluster/up.sh <1|2|3>
# Chạy thử 3 node trên 1 máy: up.sh 1 && up.sh 2 && up.sh 3
set -euo pipefail
n="${1:?dùng: up.sh <1|2|3>}"
. "$(dirname "$0")/lib.sh"
cd "$ROOT"
[ -s docker/secrets/keyfile ] || { echo "!! Thiếu docker/secrets/keyfile -> bash scripts/cluster/gen-keyfile.sh (node1) hoặc chép từ node1" >&2; exit 1; }
[ -f "docker/node$n/.env" ] || cp "docker/node$n/.env.example" "docker/node$n/.env"
docker compose -f "docker/node$n/compose.yml" --env-file "$CLUSTER_ENV" --env-file "docker/node$n/.env" up -d

if [ "${AUTO_INIT:-1}" = "1" ] && [ "$NODE1_ADDR" = "host-gateway" ]; then
  running=$(docker ps --format '{{.Names}}' 2>/dev/null | grep -cE '^node[123]-cfg$' || true)
  if [ "$running" -lt 3 ]; then
    echo ">> Đã bật node$n ($running/3 node đang chạy). Khi đủ 3 node sẽ tự khởi tạo & nạp dữ liệu mẫu."
  else
    DB="${MONGO_DB:-socialdb}"
    for _ in $(seq 1 15); do
      lx 1 mongos 27017 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1 && break
      sleep 1
    done
    ready=$(lx 1 mongos 27017 --auth "
      const d = db.getSiblingDB('$DB');
      const cfg = db.getSiblingDB('config').collections;
      const sh = ['$DB.posts', '$DB.comments'].filter(id => cfg.findOne({_id: id})).length;
      print(sh === 2 ? d.users.countDocuments({}) : -1);
    " 2>/dev/null | tail -1 || true)
    if [ -z "$ready" ] || [ "$ready" = "-1" ] || { [ "${SEED_DEMO:-1}" = "1" ] && [ "$ready" = "0" ]; }; then
      echo ">> Đã đủ 3 node ($running/3) — tự động khởi tạo & nạp dữ liệu mẫu..."
      bash "$(dirname "$0")/init.sh"
    else
      echo ">> Cụm 3 node đã sẵn sàng (users=$ready)."
    fi
  fi
elif [ "$NODE1_ADDR" != "host-gateway" ] && [ "$n" = "1" ]; then
  echo ">> Đã bật node1 (Chế độ 3 máy). Khi cả 3 máy đã up, chạy trên node1: bash scripts/cluster/init.sh (tự khởi tạo & nạp dữ liệu mẫu)."
fi
