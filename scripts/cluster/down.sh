#!/usr/bin/env bash
# Tắt container của 1 máy, GIỮ dữ liệu.  bash scripts/cluster/down.sh <1|2|3>
# Muốn xoá luôn dữ liệu: thêm --volumes (cẩn thận, không lấy lại được).
set -euo pipefail
n="${1:?dùng: down.sh <1|2|3> [--volumes]}"; shift
. "$(dirname "$0")/lib.sh"
cd "$ROOT"
docker compose -f "docker/node$n/compose.yml" --env-file "$CLUSTER_ENV" --env-file "docker/node$n/.env" down "$@"
