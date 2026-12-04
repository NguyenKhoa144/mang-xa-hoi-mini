#!/usr/bin/env bash
# Kiểm tra 1 máy TRƯỚC KHI ráp cụm 3 máy.  bash scripts/cluster/preflight.sh <1|2|3>
# - Docker, RAM, file cấu hình, keyfile (in mã băm để 3 máy so với nhau)
# - IP máy này có khớp NODE<n>_ADDR không, cổng có bị chiếm không
# - Thấy 2 máy kia không (ping + cổng, nếu máy kia đã up)
set -u
n="${1:?dùng: preflight.sh <1|2|3>}"
. "$(dirname "$0")/lib.sh"
cd "$ROOT" || exit 1
fail=0; warn=0
ok()   { echo "[OK]   $*"; }
bad()  { echo "[FAIL] $*"; fail=1; }
note() { echo "[WARN] $*"; warn=1; }
# băm sau khi bỏ khoảng trắng/CR: file chép qua Zalo/Windows đổi xuống dòng vẫn ra cùng mã nếu nội dung giống
sha()  { tr -d ' \t\r\n' < "$1" | { if command -v shasum >/dev/null; then shasum -a 256; else sha256sum; fi; } | cut -c1-12; }
LOG="docs/test-log/preflight_node${n}_${TS}.log"
{
  echo "# Preflight node$n | $(date '+%F %T %z') | $(uname -sm) | bash $BASH_VERSION"

  # 1. Docker
  if docker info >/dev/null 2>&1; then
    mem=$(docker info --format '{{.MemTotal}}'); gb=$(awk "BEGIN{printf \"%.1f\", $mem/1073741824}")
    need=$([ "$n" = 1 ] && echo 5 || echo 3)
    awk "BEGIN{exit !($gb >= $need)}" && ok "Docker chạy, RAM cho Docker ${gb} GB (cần >= ${need} GB)" \
      || bad "RAM cho Docker ${gb} GB < ${need} GB -> Docker Desktop > Settings > Resources"
  else bad "Docker chưa chạy (mở Docker Desktop)"; fi
  docker compose version >/dev/null 2>&1 && ok "$(docker compose version)" || bad "thiếu docker compose v2"

  # 2. File cấu hình chung + keyfile: 3 máy phải ra CÙNG mã băm
  if grep -q $'\r' "$CLUSTER_ENV" 2>/dev/null; then bad "cluster.env có ký tự CRLF (sửa trên Windows?) -> chạy: sed -i 's/\\r$//' docker/cluster.env"; fi
  ok "cluster.env sha256=$(sha "$CLUSTER_ENV")  <- 3 máy phải giống nhau"
  if [ -s docker/secrets/keyfile ]; then ok "keyfile     sha256=$(sha docker/secrets/keyfile)  <- 3 máy phải giống nhau"
  else bad "thiếu docker/secrets/keyfile (node1 tạo bằng gen-keyfile.sh rồi gửi cho node2, node3)"; fi

  # 3. Chế độ & IP
  if [ "$NODE1_ADDR" = host-gateway ]; then
    note "cluster.env đang ở chế độ A (1 máy). Ráp 3 máy: dùng khối chế độ B với IP thật"
  else
    myips=$( (ifconfig 2>/dev/null || ip -4 addr 2>/dev/null) | awk '/inet /{sub("addr:","",$2); sub("/.*","",$2); print $2}')
    # WSL2: IP mạng LAN là của Windows, không phải của máy ảo WSL -> đọc thêm từ ipconfig.exe
    if grep -qi microsoft /proc/version 2>/dev/null; then
      myips="$myips
$(ipconfig.exe 2>/dev/null | tr -d '\r' | grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}')"
    fi
    me=$(addr "$n")
    echo "$myips" | grep -qx "$me" && ok "IP máy này có $me = NODE${n}_ADDR" \
      || bad "NODE${n}_ADDR=$me nhưng máy này có IP: $(echo $myips | tr '\n' ' ')-> sửa cluster.env (rồi gửi lại cho cả 3 máy)"
    for o in 1 2 3; do [ "$o" = "$n" ] && continue; a=$(addr $o)
      if ping -c1 -W2 "$a" >/dev/null 2>&1 || ping -c1 -t2 "$a" >/dev/null 2>&1; then ok "ping node$o ($a)"
      else note "ping node$o ($a) không trả lời (máy tắt/khác mạng, hoặc chặn ping)"; fi
    done
  fi

  # 4. Cổng của máy này: trống, hoặc đang do chính container của cụm giữ
  for role in MONGOS RSA CFG RSB; do p=$(port "$n" $role)
    owners=$(docker ps --format '{{.Names}} {{.Ports}}' | grep -E "[:]$p->" | awk '{print $1}')
    mine=$(echo "$owners" | grep -E "^node$n-" | head -1); other=$(echo "$owners" | grep -vE "^node[123]-" | head -1)
    if [ -n "$mine" ]; then ok "cổng $p do $mine giữ (đã up)"
    elif [ -n "$other" ]; then bad "cổng $p đang bị $other chiếm (cụm dev? docker compose -f docker/compose.dev.yml stop)"
    elif command -v lsof >/dev/null && lsof -nP -iTCP:"$p" -sTCP:LISTEN 2>/dev/null | grep -q LISTEN; then bad "cổng $p đang bị chương trình khác chiếm (lsof -iTCP:$p)"
    else ok "cổng $p trống"; fi
  done

  # 5. Thấy dịch vụ của 2 máy kia (chỉ có ý nghĩa khi máy kia đã up)
  if [ "$NODE1_ADDR" != host-gateway ]; then
    for o in 1 2 3; do [ "$o" = "$n" ] && continue
      okl=""; badl=""
      for role in MONGOS RSA CFG RSB; do hp="node$o:$(port $o $role)"
        if client "mongodb://$hp/?directConnection=true&serverSelectionTimeoutMS=3000" 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1
        then okl="$okl $(port $o $role)"; else badl="$badl $(port $o $role)"; fi
      done
      [ -n "$okl" ] && ok "tới được node$o ($(addr $o)) cổng$okl"
      [ -n "$badl" ] && note "chưa tới được node$o ($(addr $o)) cổng$badl (máy chưa up.sh, hoặc tường lửa chặn)"
    done
  fi

  echo
  if [ $fail = 1 ]; then echo "KẾT QUẢ preflight node$n: CHƯA ĐẠT (sửa các dòng FAIL)"
  elif [ $warn = 1 ]; then echo "KẾT QUẢ preflight node$n: ĐẠT, có cảnh báo"
  else echo "KẾT QUẢ preflight node$n: ĐẠT"; fi
} 2>&1 | tee "$LOG"
! grep -q "CHƯA ĐẠT" "$LOG"
