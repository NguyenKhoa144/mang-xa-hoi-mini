"""Giữ các bản Neo4j trên node1..node3 khớp với MongoDB (nguồn gốc).

python -m sync.replicas status          # số User/FRIEND của từng bản so với MongoDB
python -m sync.replicas repair          # dựng lại mọi bản đang sống từ MongoDB
python -m sync.replicas backfill        # friendships trống: chép cạnh FRIEND từ bản Neo4j đầu tiên sang MongoDB
Chạy qua scripts/cluster/python_env.py để có NEO4J_URIS của 3 máy.
"""
import argparse
import json
import logging
from datetime import UTC, datetime

from pymongo import UpdateOne

from app.cypher import queries
from app.graph_replicas import GraphReplicas
from app.storage import connect
from seed.load_neo4j import CYPHER_CONSTRAINT, batched
from sync.sync_service import FIELDS as USER_FIELDS, user_row

LOG = logging.getLogger(__name__)
FRIEND_FIELDS = {"_id": 0, "low": 1, "high": 1, "since": 1}
COUNT_USERS = "MATCH (u:User) RETURN count(u) AS n"
COUNT_FRIENDS = """
MATCH (a:User)-[:FRIEND]-(b:User) WHERE a.userId < b.userId
RETURN count(DISTINCT [a.userId, b.userId]) AS n
"""


def replicas_of(graph):
    if not isinstance(graph, GraphReplicas):
        raise SystemExit("Chưa bật nhân bản: đặt NEO4J_URIS hoặc chạy qua scripts/cluster/python_env.py")
    return graph.replicas


def backfill(db, replica):
    """Lần đầu bật nhân bản: friendships trong MongoDB có thể trống (đồ thị nạp thẳng từ CSV)."""
    rows = replica.run(queries.GRAPH_FRIENDS, {}, timeout=60)
    ops = [UpdateOne({"_id": f"{r['low']}-{r['high']}"},
                     {"$setOnInsert": {"low": r["low"], "high": r["high"], "since": datetime.now(UTC)}},
                     upsert=True) for r in rows]
    for group in batched(ops, 5000):
        db.friendships.bulk_write(group, ordered=False)
    return len(ops)


def repair(db, replica):
    """Đưa một bản Neo4j về đúng dữ liệu MongoDB: thêm thiếu, xoá thừa. Chạy lại nhiều lần vẫn an toàn."""
    def run(text, **params):
        return replica.run(text, params, write=True, timeout=60)

    run(CYPHER_CONSTRAINT)
    run(queries.SYNC_INDEX)
    seen = set()
    for batch in batched(db.users.find({}, USER_FIELDS), 500):
        rows = [user_row(u) for u in batch]
        run(queries.SYNC_USERS, rows=rows)
        seen.update(r["userId"] for r in rows)
    pruned_users = 0
    if seen:
        extra = [r["userId"] for r in run(queries.GRAPH_USER_IDS) if r["userId"] not in seen]
        for ids in batched(extra, 500):
            run(queries.PRUNE_USERS, ids=ids)
        pruned_users = len(extra)

    mongo = {(r["low"], r["high"]): r.get("since") for r in db.friendships.find({}, FRIEND_FIELDS)}
    if not mongo and run(COUNT_FRIENDS)[0]["n"]:
        raise RuntimeError(f"{replica.name}: MongoDB friendships trống nhưng Neo4j có cạnh. Chạy backfill trước.")
    rows = [{"low": a, "high": b, "since": s} for (a, b), s in mongo.items()]
    for group in batched(rows, 5000):
        run(queries.SYNC_FRIENDS, rows=group)
    neo = {(r["low"], r["high"]) for r in run(queries.GRAPH_FRIENDS)}
    extra = [{"low": a, "high": b} for a, b in neo - mongo.keys()]
    for group in batched(extra, 5000):
        run(queries.DELETE_FRIENDS, rows=group)
    return {"users": len(seen), "prunedUsers": pruned_users, "friends": len(mongo), "prunedFriends": len(extra)}


def ensure_friendships(db, graph):
    """Nếu friendships trống, chép cạnh từ bản Neo4j sống đầu tiên (node1 trước)."""
    if db.friendships.estimated_document_count():
        return 0
    for r in graph.replicas:
        if r.ping() and r.run(COUNT_FRIENDS, {}, timeout=30)[0]["n"]:
            n = backfill(db, r)
            LOG.warning("friendships trống: đã chép %s cạnh từ %s sang MongoDB.", n, r.name)
            return n
    return 0


def keep_in_sync(db, graph, stop, interval=3):
    """Chạy nền trong app: bản nào chưa khớp mà đã tới được thì dựng lại rồi cho nhận đọc."""
    while not stop.is_set():
        try:
            ensure_friendships(db, graph)
            for r in graph.replicas:
                if r.fresh or stop.is_set() or not r.ping():
                    continue
                with r.lock:
                    stats = repair(db, r)
                    r.fresh, r.down_until, r.last_error = True, 0.0, None
                LOG.info("Neo4j %s đã khớp MongoDB: %s", r.name, stats)
        except Exception:  # noqa: BLE001 - vòng nền không được chết; thử lại sau
            LOG.exception("Chưa dựng lại được bản Neo4j, thử lại sau.")
        stop.wait(interval)


def status(db, graph):
    out = {"mongo": {"users": db.users.count_documents({}),
                     "friendships": db.friendships.count_documents({})}, "neo4j": []}
    for r in replicas_of(graph):
        row = {"name": r.name, "uri": r.uri}
        try:
            row["users"] = r.run(COUNT_USERS, {}, timeout=10)[0]["n"]
            row["friends"] = r.run(COUNT_FRIENDS, {}, timeout=10)[0]["n"]
            row["match"] = (row["users"] == out["mongo"]["users"]
                            and row["friends"] == out["mongo"]["friendships"])
        except Exception as exc:  # noqa: BLE001
            row["error"] = str(exc)[:160]
            row["match"] = False
        out["neo4j"].append(row)
    return out


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["status", "repair", "backfill"])
    args = ap.parse_args()
    with connect() as (db, graph):
        reps = replicas_of(graph)
        if args.action == "backfill":
            print(json.dumps({"copiedToMongo": ensure_friendships(db, graph)}))
        elif args.action == "repair":
            ensure_friendships(db, graph)
            for r in reps:
                if not r.ping():
                    print(json.dumps({"name": r.name, "skipped": "không tới được", "error": r.last_error}))
                    continue
                print(json.dumps({"name": r.name, **repair(db, r)}))
        result = status(db, graph)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(not all(n["match"] for n in result["neo4j"]))


if __name__ == "__main__":
    raise SystemExit(main())
