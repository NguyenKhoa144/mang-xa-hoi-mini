#!/usr/bin/env bash
# GĐ5 — Kiểm tra cụm 3 máy từ một máy bất kỳ (dùng container mongosh tạm, phân giải node1..3 như các node).
#   T1: thấy đủ 12 cổng của 3 máy  ·  T2: mỗi RS 1 PRIMARY + 2 SECONDARY  ·  T3: 2 shard, posts & comments đã shard
#   + ghi/đọc thử bằng user ứng dụng qua từng mongos (w:majority)
set -uo pipefail
. "$(dirname "$0")/lib.sh"
DB="${MONGO_DB:-socialdb}"
LOG="$ROOT/docs/test-log/GD5_cluster_${TS}.log"
fail=0
{
  echo "# GĐ5 — cụm 3 máy | $(date '+%F %T %z') | chạy từ $(hostname -s) | NODE_ADDR: $NODE1_ADDR, $NODE2_ADDR, $NODE3_ADDR"
  echo; echo "## T1 — kết nối tới 3 máy"
  for n in 1 2 3; do for role in MONGOS CFG RSA RSB; do
    hp="node$n:$(port $n $role)"
    if client "mongodb://$hp/?directConnection=true" 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1; then echo "[OK]   $hp ($role)"
    else echo "[FAIL] $hp ($role)"; fail=1; fi
  done; done

  echo; echo "## T2 — trạng thái replica set"
  for spec in "cfgRS CFG" "rsA RSA" "rsB RSB"; do
    set -- $spec
    out=$(client "$(admin_uri "$(rs_hosts $2)" "$1")" '
      const s = rs.status();
      s.members.forEach(m => print(`  ${m.name.padEnd(12)} ${m.stateStr.padEnd(10)} health=${m.health}`));
      print(`SUMMARY ${s.set} primary=${s.members.filter(m=>m.stateStr==="PRIMARY").length} secondary=${s.members.filter(m=>m.stateStr==="SECONDARY").length}`);' 2>&1)
    echo "$out"
    echo "$out" | grep -q "primary=1 secondary=2" && echo "[OK]   $1: 1 PRIMARY + 2 SECONDARY" || { echo "[FAIL] $1"; fail=1; }
  done

  echo; echo "## T3 — sh.status() qua mongos"
  out=$(client "$(admin_uri "$(mongos_hosts)")" "
    sh.status();
    const shards = db.adminCommand({listShards:1}).shards.map(s => s._id + ' ' + s.host).sort();
    print('SHARDS ' + JSON.stringify(shards));
    const cfg = db.getSiblingDB('config');
    for (const c of ['posts','comments']) { const x = cfg.collections.findOne({_id:'$DB.'+c}); print('KEY $DB.' + c + ' ' + JSON.stringify(x ? x.key : null)); }
    print('WC ' + JSON.stringify(db.adminCommand({getDefaultRWConcern:1}).defaultWriteConcern));" 2>&1)
  echo "$out"
  echo "$out" | grep -q 'SHARDS \["rsA rsA/' && echo "$out" | grep -q '"rsB rsB/' && echo "[OK]   2 shard rsA, rsB" || { echo "[FAIL] shard"; fail=1; }
  echo "$out" | grep -q 'KEY '"$DB"'.posts {"authorId":"hashed"}' && echo "[OK]   posts shard {authorId: hashed}" || { echo "[FAIL] posts"; fail=1; }
  echo "$out" | grep -q 'KEY '"$DB"'.comments {"postId":"hashed"}' && echo "[OK]   comments shard {postId: hashed}" || { echo "[FAIL] comments"; fail=1; }

  echo; echo "## Bảo mật: không đăng nhập thì bị từ chối"
  r=$(client "mongodb://$(mongos_hosts)/" 'try { db.adminCommand({listShards:1}); print("NOAUTH allowed") } catch (e) { print("NOAUTH " + e.codeName) }' 2>&1)
  echo "$r" | grep -q "NOAUTH Unauthorized" && echo "[OK]   truy cập không đăng nhập bị từ chối (Unauthorized)" || { echo "[FAIL] cụm chưa bật xác thực: $r"; fail=1; }

  echo; echo "## Ghi/đọc bằng user ứng dụng qua từng mongos"
  for n in 1 2 3; do
    hp="node$n:$(port $n MONGOS)"
    r=$(client "mongodb://$MONGO_APP_USER:$MONGO_APP_PASSWORD@$hp/$DB?authSource=admin&w=majority" "
      const id = 'probe-node$n-$TS';
      db.posts.insertOne({_id:id, authorId:$n, content:'probe', createdAt:new Date()});
      const ok = db.posts.findOne({_id:id, authorId:$n}) !== null; db.posts.deleteOne({_id:id, authorId:$n}); print('RW ' + ok);" 2>&1)
    echo "$r" | grep -q "RW true" && echo "[OK]   ghi + đọc qua mongos $hp" || { echo "[FAIL] mongos $hp: $r"; fail=1; }
  done
  echo
  [ $fail -eq 0 ] && echo "KẾT QUẢ GĐ5 (T1, T2, T3 trên cụm 3 node): ĐẠT" || echo "KẾT QUẢ GĐ5: CHƯA ĐẠT"
} 2>&1 | tee "$LOG"
grep -q "): ĐẠT$" "$LOG"
