#!/usr/bin/env bash
# GĐ1 — Khởi tạo cụm: cfgRS, rsA, rsB -> addShard -> enableSharding -> shardCollection -> index.
# Chạy lại nhiều lần được (idempotent): bước nào đã làm thì bỏ qua.
#   MODE=dev  (mặc định) dùng docker/compose.dev.yml, mỗi RS 3 thành viên
#   MODE=lite dùng docker/compose.lite.yml, mỗi RS 1 thành viên
set -euo pipefail
cd "$(dirname "$0")/.."
MODE="${MODE:-dev}"
COMPOSE="docker compose -f docker/compose.${MODE}.yml --env-file ${ENV_FILE:-.env}"
DB="${MONGO_DB:-socialdb}"
# file .env do người dùng tạo, shellcheck không đọc trước được
# shellcheck disable=SC1090,SC1091
if [ -f "${ENV_FILE:-.env}" ]; then set -a; . "${ENV_FILE:-.env}"; set +a; DB="${MONGO_DB:-socialdb}"; fi

if [ "$MODE" = "lite" ]; then NODES="1"; else NODES="1 2 3"; fi

msh() { # msh <service> <port> <js>
  $COMPOSE exec -T "$1" mongosh --quiet --port "$2" --eval "$3"
}

members() { # members <role> <port>
  local i=0 out=""
  for n in $NODES; do out+="{_id:$i,host:'n$n-$1:$2'},"; i=$((i+1)); done
  echo "[${out%,}]"
}

wait_ping() { # wait_ping <service> <port>
  for _ in $(seq 1 60); do
    if msh "$1" "$2" 'db.adminCommand({ping:1}).ok' 2>/dev/null | grep -q 1; then return 0; fi
    sleep 2
  done
  echo "!! $1:$2 không phản hồi" >&2; return 1
}

init_rs() { # init_rs <rsName> <role> <port> <configsvr:true|false>
  local rs=$1 role=$2 port=$3 cfg=$4 svc="n1-$2"
  for n in $NODES; do wait_ping "n$n-$role" "$port"; done
  echo ">> Khởi tạo replica set $rs"
  msh "$svc" "$port" "
    try { rs.status(); print('   $rs đã khởi tạo trước đó, bỏ qua'); }
    catch (e) {
      if (e.codeName !== 'NotYetInitialized') throw e;
      rs.initiate({_id:'$rs', configsvr:$cfg, members:$(members "$role" "$port")});
      print('   rs.initiate($rs) OK');
    }"
  # chờ có PRIMARY
  for _ in $(seq 1 60); do
    if msh "$svc" "$port" 'db.hello().isWritablePrimary || rs.status().members.some(m=>m.stateStr==="PRIMARY")' 2>/dev/null | grep -q true; then
      echo "   $rs đã có PRIMARY"; return 0; fi
    sleep 2
  done
  echo "!! $rs chưa bầu được PRIMARY" >&2; return 1
}

init_rs cfgRS cfg 27019 true
init_rs rsA   rsa 27018 false
init_rs rsB   rsb 27020 false

hosts() { local out=""; for n in $NODES; do out+="n$n-$1:$2,"; done; echo "${out%,}"; }

echo ">> Chờ mongos"
wait_ping n1-mongos 27017

echo ">> addShard, enableSharding, shardCollection, index (db=$DB)"
msh n1-mongos 27017 "
  const have = db.adminCommand({listShards:1}).shards.map(s => s._id);
  for (const [id, h] of [['rsA','rsA/$(hosts rsa 27018)'], ['rsB','rsB/$(hosts rsb 27020)']]) {
    if (have.includes(id)) print('   shard ' + id + ' đã có');
    else { sh.addShard(h); print('   addShard ' + h); }
  }
  // Ghi mặc định w:majority cho cả cụm
  db.adminCommand({setDefaultRWConcern:1, defaultWriteConcern:{w:'majority'}});
  print('   defaultWriteConcern = majority');

  sh.enableSharding('$DB');
  const d = db.getSiblingDB('$DB');
  // users: không shard, index unique
  d.users.createIndex({username:1}, {unique:true, name:'ux_username'});
  d.users.createIndex({userId:1},   {unique:true, name:'ux_userId'});
  // posts: shard theo authorId hashed
  sh.shardCollection('$DB.posts', {authorId:'hashed'});
  d.posts.createIndex({authorId:1, createdAt:-1}, {name:'ix_author_created'});
  // comments: shard theo postId hashed
  sh.shardCollection('$DB.comments', {postId:'hashed'});
  d.comments.createIndex({postId:1, createdAt:1}, {name:'ix_post_created'});
  // friendships: nguồn gốc quan hệ bạn bè (_id = 'nhỏ-lớn'), Neo4j dựng lại từ đây
  d.friendships.createIndex({low:1}, {name:'ix_low'});
  d.friendships.createIndex({high:1}, {name:'ix_high'});
  print('   posts, comments đã shard; index đã tạo');
"
echo "== Xong. Kiểm tra: bash scripts/test-t2.sh && bash scripts/test-t3.sh"
