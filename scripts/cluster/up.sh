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
