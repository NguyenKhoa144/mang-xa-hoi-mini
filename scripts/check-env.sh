#!/usr/bin/env bash
# T0 — Kiểm tra môi trường phát triển của 1 máy (Docker, Compose, Git, Python >= 3.11, RAM Docker).
# Dùng: bash scripts/check-env.sh [file_log]
set -uo pipefail
LOG="${1:-docs/test-log/T0_check-env_$(hostname -s 2>/dev/null || echo host).log}"
mkdir -p "$(dirname "$LOG")"
fail=0
ok()  { echo "[OK]   $*"; }
bad() { echo "[FAIL] $*"; fail=1; }
{
  echo "# T0 — kiểm tra môi trường | $(date '+%Y-%m-%d %H:%M:%S %z') | $(uname -sm)"
  if command -v docker >/dev/null; then ok "docker client: $(docker --version)"; else bad "chưa cài docker"; fi
  if docker info >/dev/null 2>&1; then
    ok "docker daemon đang chạy: server $(docker info --format '{{.ServerVersion}}')"
    mem=$(docker info --format '{{.MemTotal}}'); memgb=$(awk "BEGIN{printf \"%.1f\", $mem/1024/1024/1024}")
    if awk "BEGIN{exit !($mem >= 7.5*1024*1024*1024)}"; then ok "RAM cấp cho Docker: ${memgb} GB (>= 8 GB)"
    else bad "RAM cấp cho Docker: ${memgb} GB (< 8 GB) -> tăng trong Docker Desktop hoặc dùng compose.lite.yml"; fi
  else bad "docker daemon không chạy (mở Docker Desktop)"; fi
  if docker compose version >/dev/null 2>&1; then ok "$(docker compose version)"; else bad "thiếu docker compose v2"; fi
  if command -v git >/dev/null; then ok "$(git --version)"; else bad "chưa cài git"; fi
  PY=$(command -v python3.11 || command -v python3 || true)
  if [ -n "$PY" ]; then
    v=$("$PY" -c 'import sys;print("%d.%d"%sys.version_info[:2])')
    if "$PY" -c 'import sys;sys.exit(0 if sys.version_info>=(3,11) else 1)'; then ok "python $v ($PY)"
    else bad "python $v < 3.11"; fi
  else bad "chưa cài python3"; fi
  if [ -f .env ]; then ok ".env đã có"; else echo "[WARN] chưa có .env -> cp .env.example .env"; fi
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "[WARN] Không có kho Git ở đây. Kiểm tra .env trong bản clone."
  elif git ls-files --error-unmatch .env >/dev/null 2>&1; then
    bad ".env đang được Git theo dõi"
  elif git check-ignore -q .env 2>/dev/null; then ok ".env nằm trong .gitignore"; else bad ".env CHƯA bị .gitignore"; fi
  [ $fail -eq 0 ] && echo "KẾT QUẢ T0: ĐẠT" || echo "KẾT QUẢ T0: CHƯA ĐẠT"
  exit "$fail"
} 2>&1 | tee "$LOG"
