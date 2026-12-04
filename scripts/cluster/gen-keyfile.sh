#!/usr/bin/env bash
# Tạo keyFile xác thực nội bộ giữa các mongod/mongos. Tạo MỘT lần trên node1,
# rồi chép CÙNG file docker/secrets/keyfile sang node2, node3 (USB/AirDrop/scp). Không commit.
set -euo pipefail
cd "$(dirname "$0")/../.."
f=docker/secrets/keyfile
if [ -s "$f" ]; then echo "Đã có $f (giữ nguyên). Xoá tay nếu muốn tạo lại — khi đó phải chép lại cho cả 3 máy."; exit 0; fi
mkdir -p docker/secrets
openssl rand -base64 756 > "$f" 2>/dev/null || docker run --rm mongo:8.0 openssl rand -base64 756 > "$f"
chmod 600 "$f"
echo "Đã tạo $f ($(wc -c < "$f") byte). Chép file này sang docker/secrets/ của node2, node3."
