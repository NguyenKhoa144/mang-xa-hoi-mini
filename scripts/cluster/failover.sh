#!/usr/bin/env bash
# Kiểm thử chịu lỗi 1 máy: tắt node1 (đang giữ PRIMARY của cả 3 RS) -> node2/node3 bầu PRIMARY mới,
# ứng dụng vẫn ghi w:majority qua mongos node2/node3 -> bật node1 lại, node1 bắt kịp và lấy lại PRIMARY (priority 2).
#   Chạy thử 3 node trên 1 máy:  bash scripts/cluster/failover.sh
#   3 máy thật: chạy trên node2 với --manual, script dừng chờ người ở node1 tắt/bật Docker.
set -uo pipefail
. "$(dirname "$0")/lib.sh"
DB="${MONGO_DB:-socialdb}"
RUN_ID="tv3-$(date +%s)-$$-$RANDOM"
MANUAL=0; [ "${1:-}" = "--manual" ] && MANUAL=1
LOG="$ROOT/docs/test-log/GD5_failover_${TS}.log"
SURV="node2:$(port 2 MONGOS),node3:$(port 3 MONGOS)"
prim() { client "$(admin_uri "$(rs_hosts $2)" "$1")" 'const p = rs.status().members.find(m=>m.stateStr==="PRIMARY"); print(p ? p.name : "none")' 2>/dev/null | tail -1; }
{
  echo "# GĐ5 — failover 1 máy | $(date '+%F %T %z')"
  echo "Mã phép thử: $RUN_ID"
  echo "PRIMARY trước: cfgRS=$(prim cfgRS CFG) rsA=$(prim rsA RSA) rsB=$(prim rsB RSB)"
  if [ $MANUAL = 1 ]; then read -rp ">> Tắt Docker trên node1 rồi nhấn Enter... " _ </dev/tty
  else docker stop node1-mongos node1-cfg node1-rsa node1-rsb >/dev/null && echo ">> Đã tắt node1 (mongos, cfg, rsa, rsb) lúc $(date +%T)"; fi
  t0=$(date +%s)
  for _ in $(seq 1 60); do
    a=$(prim rsA RSA); b=$(prim rsB RSB); c=$(prim cfgRS CFG)
    [[ "$a" == node[23]* && "$b" == node[23]* && "$c" == node[23]* ]] && break; sleep 2
  done
  echo "PRIMARY mới sau $(( $(date +%s) - t0 ))s: cfgRS=$c rsA=$a rsB=$b"
  elected=0
  [[ "$a" == node[23]* && "$b" == node[23]* && "$c" == node[23]* ]] && elected=1
  r=$(client "mongodb://$MONGO_APP_USER:$MONGO_APP_PASSWORD@$SURV/$DB?authSource=admin&w=majority" "
    const docs = Array.from({length:100}, (_,i) => ({_id:'$RUN_ID-'+i, authorId:i+1, content:'failover', probeRun:'$RUN_ID', createdAt:new Date()}));
    const r = db.posts.insertMany(docs, {writeConcern:{w:'majority', wtimeout:15000}});
    print('WRITE ' + Object.keys(r.insertedIds).length + ' COUNT ' + db.posts.countDocuments({probeRun:'$RUN_ID'}));" 2>&1)
  echo "$r"
  ok=0; echo "$r" | grep -q "WRITE 100 COUNT 100" && ok=1
  [ $ok = 1 ] && echo "[OK]   mất node1 vẫn ghi w:majority 100 bài qua mongos node2/node3" || echo "[FAIL] không ghi được khi mất node1"
  if [ $MANUAL = 1 ]; then read -rp ">> Bật lại Docker trên node1 (bash scripts/cluster/up.sh 1) rồi nhấn Enter... " _ </dev/tty
  else docker start node1-cfg node1-rsa node1-rsb node1-mongos >/dev/null && echo ">> Đã bật lại node1"; fi
  for _ in $(seq 1 90); do
    [[ "$(prim rsA RSA)" == node1* && "$(prim rsB RSB)" == node1* && "$(prim cfgRS CFG)" == node1* ]] && break; sleep 2
  done
  echo "PRIMARY sau khi node1 trở lại: cfgRS=$(prim cfgRS CFG) rsA=$(prim rsA RSA) rsB=$(prim rsB RSB)"
  restored=1
  for spec in "cfgRS CFG" "rsA RSA" "rsB RSB"; do
    set -- $spec
    client "$(admin_uri "$(rs_hosts "$2")" "$1")" 'const m=rs.status().members;print("HEALTH "+(m.filter(x=>x.health===1 && x.stateStr==="PRIMARY").length===1 && m.filter(x=>x.health===1 && x.stateStr==="SECONDARY").length===2));' | grep -q 'HEALTH true' || restored=0
  done
  n1=$(client "$(admin_uri "$(mongos_hosts)")" "print('N ' + db.getSiblingDB('$DB').posts.countDocuments({probeRun:'$RUN_ID'}))" 2>&1 | grep '^N ')
  echo "Đọc lại qua mongos sau khi node1 trở lại: $n1 (mong đợi N 100)"
  client "$(admin_uri "$(mongos_hosts)")" "db.getSiblingDB('$DB').posts.deleteMany({probeRun:'$RUN_ID'})" >/dev/null 2>&1
  [ $restored = 1 ] && [ $elected = 1 ] && [ $ok = 1 ] && [ "$n1" = "N 100" ] && echo "KẾT QUẢ failover 1 máy: ĐẠT" || echo "KẾT QUẢ failover 1 máy: CHƯA ĐẠT"
} 2>&1 | tee "$LOG"
grep -q "failover 1 máy: ĐẠT" "$LOG"
