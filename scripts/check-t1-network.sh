#!/usr/bin/env bash
# T1 — (cần 3 máy thật) kiểm tra 3 máy phân giải tên và thông cổng với nhau.
# Chạy trên TỪNG máy sau khi đã sửa /etc/hosts:  bash scripts/check-t1-network.sh
set -uo pipefail
HOSTS="${HOSTS:-node1 node2 node3}"
PORTS="${PORTS:-27017 27018 27019 27020}"
LOG="docs/test-log/T1_network_$(hostname -s).log"; mkdir -p docs/test-log
fail=0
{
  echo "# T1 — mạng 3 máy | $(date '+%F %T %z') | từ $(hostname -s)"
  for h in $HOSTS; do
    ip=$( (getent hosts "$h" 2>/dev/null || dscacheutil -q host -a name "$h" 2>/dev/null | awk '/ip_address/{print $2" x"}') | awk 'NR==1{print $1}')
    if [ -z "$ip" ]; then echo "[FAIL] không phân giải được $h (thêm vào /etc/hosts)"; fail=1; continue; fi
    if ping -c1 -W2 "$h" >/dev/null 2>&1; then echo "[OK]   ping $h ($ip)"; else echo "[WARN] ping $h ($ip) không trả lời (có thể do firewall)"; fi
    for p in $PORTS; do
      if nc -z -w2 "$h" "$p" 2>/dev/null; then echo "[OK]   $h:$p mở"; else echo "[FAIL] $h:$p đóng"; fail=1; fi
    done
  done
  [ $fail -eq 0 ] && echo "KẾT QUẢ T1: ĐẠT" || echo "KẾT QUẢ T1: CHƯA ĐẠT"
  exit "$fail"
} 2>&1 | tee "$LOG"
