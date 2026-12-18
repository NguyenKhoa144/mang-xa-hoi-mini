#!/usr/bin/env bash
# T3 — sh.status(): có 2 shard (rsA, rsB); posts và comments đã shard đúng khoá.
# Lưu sh.status() vào docs/test-log/.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
MODE="${MODE:-dev}"
COMPOSE="docker compose -f docker/compose.${MODE}.yml --env-file ${ENV_FILE:-.env}"
DB="${MONGO_DB:-socialdb}"
TS=$(date '+%Y%m%d_%H%M%S')
LOG="docs/test-log/T3_sh-status_${TS}.log"
mkdir -p docs/test-log
{
  echo "# T3 — sh.status() | $(date '+%F %T %z') | MODE=$MODE | db=$DB"
  echo
  echo "## sh.status()"
  $COMPOSE exec -T n1-mongos mongosh --quiet --eval 'sh.status()'
  echo
  echo "## Kiểm tra tự động"
  $COMPOSE exec -T n1-mongos mongosh --quiet --eval "
    let ok = true;
    const shards = db.adminCommand({listShards:1}).shards.map(s => s._id).sort();
    print('shards = ' + JSON.stringify(shards));
    if (JSON.stringify(shards) !== JSON.stringify(['rsA','rsB'])) { ok = false; print('[FAIL] cần đúng 2 shard rsA, rsB'); }
    else print('[OK]   2 shard: rsA, rsB');
    const cfg = db.getSiblingDB('config');
    for (const [c, key] of [['posts', {authorId:'hashed'}], ['comments', {postId:'hashed'}]]) {
      const col = cfg.collections.findOne({_id: '$DB.' + c});
      if (col && JSON.stringify(col.key) === JSON.stringify(key)) print('[OK]   $DB.' + c + ' shard key ' + JSON.stringify(col.key));
      else { ok = false; print('[FAIL] $DB.' + c + ' chưa shard đúng khoá ' + JSON.stringify(key)); }
      const chunks = cfg.chunks.aggregate([{\$match:{uuid: col ? col.uuid : null}}, {\$group:{_id:'\$shard', n:{\$sum:1}}}]).toArray();
      print('       chunk theo shard: ' + JSON.stringify(chunks));
    }
    const u = cfg.collections.findOne({_id: '$DB.users'});
    print(u ? '[WARN] users đang bị shard (thiết kế: không shard)' : '[OK]   users không shard (đúng thiết kế)');
    const idx = db.getSiblingDB('$DB').users.getIndexes().filter(i => i.unique).map(i => i.name);
    print('       users unique index: ' + JSON.stringify(idx));
    const wc = db.adminCommand({getDefaultRWConcern:1}).defaultWriteConcern;
    print('       defaultWriteConcern = ' + JSON.stringify(wc));
    print(ok ? 'KẾT QUẢ T3: ĐẠT' : 'KẾT QUẢ T3: CHƯA ĐẠT');
  "
} 2>&1 | tee "$LOG"
grep -q "KẾT QUẢ T3: ĐẠT" "$LOG"
