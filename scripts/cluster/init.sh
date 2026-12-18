#!/usr/bin/env bash
# GĐ5 — Khởi tạo cụm 3 máy. Chạy MỘT lần trên node1, sau khi cả 3 máy đã `up.sh`.
# Chạy lại được: bước nào đã làm thì bỏ qua.
#  1. kiểm tra node1 thấy cfg/rsA/rsB của node2, node3 qua tên máy
#  2. rs.initiate cfgRS, rsA, rsB (thành viên node1 ưu tiên làm PRIMARY: priority 2)
#  3. tạo user admin (localhost exception) trên rsA, rsB và qua mongos
#  4. addShard, w:majority, shardCollection, index, user ứng dụng
set -euo pipefail
. "$(dirname "$0")/lib.sh"
DB="${MONGO_DB:-socialdb}"

wait_local() { # wait_local <role> <port>
  for _ in $(seq 1 60); do lx 1 "$1" "$2" 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1 && return 0; sleep 2; done
  echo "!! node1-$1 không phản hồi" >&2; exit 1
}

echo ">> 1. Kiểm tra kết nối từ node1 tới 3 máy"
for spec in "CFG cfg 27019" "RSA rsa 27018" "RSB rsb 27020"; do
  set -- $spec; role=$1 r=$2
  wait_local "$r" "$3"
  for n in 1 2 3; do
    hp="node$n:$(port $n $role)"
    ok=0
    for _ in $(seq 1 30); do
      if docker exec node1-$r mongosh --quiet --host "$hp" --eval 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1; then ok=1; break; fi
      sleep 2
    done
    [ $ok = 1 ] && echo "   [OK] node1 -> $hp ($role)" || { echo "!! node1 không tới được $hp — kiểm tra máy node$n đã up, IP trong cluster.env, tường lửa" >&2; exit 1; }
  done
done

init_rs() { # init_rs <rsName> <ROLE> <role> <internal port> <configsvr>
  local rs=$1 ROLE=$2 r=$3 p=$4 cfg=$5
  local members
  members="[{_id:0,host:'node1:$(port 1 $ROLE)',priority:2},{_id:1,host:'node2:$(port 2 $ROLE)',priority:1},{_id:2,host:'node3:$(port 3 $ROLE)',priority:1}]"
  echo ">> 2. Replica set $rs: $members"
  # Đã có user thì lệnh không xác thực sẽ bị từ chối -> thử cả hai cách
  if lx 1 "$r" "$p" 'rs.status().ok' 2>/dev/null | grep -q 1 || lx 1 "$r" "$p" --auth 'rs.status().ok' 2>/dev/null | grep -q 1; then
    echo "   $rs đã khởi tạo, bỏ qua"
  else
    lx 1 "$r" "$p" "rs.initiate({_id:'$rs', configsvr:$cfg, members:$members}).ok" | grep -q 1
    echo "   rs.initiate($rs) OK"
  fi
  for _ in $(seq 1 60); do
    if lx 1 "$r" "$p" 'db.hello().isWritablePrimary' 2>/dev/null | grep -q true; then echo "   node1 là PRIMARY của $rs"; return 0; fi
    sleep 2
  done
  echo "!! node1 chưa thành PRIMARY của $rs" >&2; exit 1
}
init_rs cfgRS CFG cfg 27019 true
init_rs rsA   RSA rsa 27018 false
init_rs rsB   RSB rsb 27020 false

create_admin() { # create_admin <role> <port> ; dùng localhost exception nếu chưa có user
  if lx 1 "$1" "$2" --auth 'db.runCommand({connectionStatus:1}).authInfo.authenticatedUsers.length' 2>/dev/null | grep -q 1; then
    echo "   admin đã có trên node1-$1"
  else
    lx 1 "$1" "$2" "db.getSiblingDB('admin').createUser({user:'$MONGO_ADMIN_USER', pwd:'$MONGO_ADMIN_PASSWORD', roles:['root']}); print('   tạo admin trên node1-$1')"
  fi
}
echo ">> 3. Tạo tài khoản quản trị"
create_admin rsa 27018      # user cục bộ của shard (bảo trì trực tiếp rsA)
create_admin rsb 27020      # user cục bộ của shard rsB
for _ in $(seq 1 60); do lx 1 mongos 27017 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1 && break; sleep 2; done
create_admin mongos 27017   # user của cụm (lưu trên cfgRS)

echo ">> 4. Shard, w:majority, shardCollection, index (db=$DB)"
lx 1 mongos 27017 --auth "
  const have = db.adminCommand({listShards:1}).shards.map(s => s._id);
  for (const [id, h] of [['rsA','rsA/$(rs_hosts RSA)'], ['rsB','rsB/$(rs_hosts RSB)']]) {
    if (have.includes(id)) print('   shard ' + id + ' đã có'); else { sh.addShard(h); print('   addShard ' + h); }
  }
  db.adminCommand({setDefaultRWConcern:1, defaultWriteConcern:{w:'majority'}});
  sh.enableSharding('$DB');
  const d = db.getSiblingDB('$DB');
  d.users.createIndex({username:1}, {unique:true, name:'ux_username'});
  d.users.createIndex({userId:1},   {unique:true, name:'ux_userId'});
  sh.shardCollection('$DB.posts', {authorId:'hashed'});
  d.posts.createIndex({authorId:1, createdAt:-1}, {name:'ix_author_created'});
  sh.shardCollection('$DB.comments', {postId:'hashed'});
  d.comments.createIndex({postId:1, createdAt:1}, {name:'ix_post_created'});
  // friendships: nguồn gốc quan hệ bạn bè (_id = 'nhỏ-lớn'), Neo4j dựng lại từ đây
  d.friendships.createIndex({low:1}, {name:'ix_low'});
  d.friendships.createIndex({high:1}, {name:'ix_high'});
  if (!d.getSiblingDB('admin').getUser('$MONGO_APP_USER')) {
    d.getSiblingDB('admin').createUser({user:'$MONGO_APP_USER', pwd:'$MONGO_APP_PASSWORD', roles:[{role:'readWrite', db:'$DB'}]});
    print('   tạo user ứng dụng $MONGO_APP_USER (readWrite $DB)');
  }
  print('   w:majority, posts/comments đã shard, index đã tạo');
"
echo ">> 5. Neo4j schema & dữ liệu mẫu (SEED_DEMO=${SEED_DEMO:-1})"
if docker ps --format '{{.Names}}' 2>/dev/null | grep -qx 'node1-neo4j'; then
  for _ in $(seq 1 45); do
    docker exec node1-neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" "RETURN 1;" >/dev/null 2>&1 && break
    sleep 2
  done
  docker exec -i node1-neo4j cypher-shell -u "$NEO4J_USER" -p "$NEO4J_PASSWORD" < "$ROOT/scripts/neo4j/schema.cypher" >/dev/null
  echo "   Neo4j schema (user_userId_unique) OK"
fi
if [ "${SEED_DEMO:-1}" = "1" ]; then
  bash "$(dirname "$0")/seed.sh"
else
  echo "   Bỏ qua nạp dữ liệu mẫu (SEED_DEMO=0)."
fi
echo "== Xong. Chuỗi kết nối cho ứng dụng:"
echo "   mongodb://$MONGO_APP_USER:***@$(mongos_hosts)/$DB?authSource=admin&w=majority"
echo "   Kiểm tra: bash scripts/cluster/test.sh"
