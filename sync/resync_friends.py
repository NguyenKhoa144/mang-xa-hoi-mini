"""Dựng lại cạnh FRIEND trong Neo4j từ collection friendships của MongoDB (nguồn gốc).

python -m sync.resync_friends                       # thêm cạnh còn thiếu
python -m sync.resync_friends --prune               # xoá thêm cạnh Neo4j không có trong MongoDB
python -m sync.resync_friends --import-csv FILE     # nạp cặp bạn từ CSV seed vào MongoDB trước
Chạy sau sync.resync_users (hoặc khi worker đồng bộ đã bắt kịp) để User đã có đủ trong Neo4j.
"""
import argparse
import csv
import json
from datetime import UTC, datetime

from pymongo import UpdateOne

from app.cypher import queries
from app.storage import connect, cypher
from seed.load_neo4j import batched

FIELDS = {"_id": 0, "low": 1, "high": 1, "since": 1}


def import_csv(db, path, cols=("userId1", "userId2")):
    ops = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            a, b = int(row[cols[0]]), int(row[cols[1]])
            if a == b:
                continue
            low, high = sorted((a, b))
            ops.append(UpdateOne({"_id": f"{low}-{high}"},
                                 {"$setOnInsert": {"low": low, "high": high, "since": datetime.now(UTC)}},
                                 upsert=True))
    for group in batched(ops, 5000):
        db.friendships.bulk_write(group, ordered=False)
    return len(ops)


def friend_differences(db, graph):
    mongo = {(r["low"], r["high"]) for r in db.friendships.find({}, FIELDS)}
    neo = {(r["low"], r["high"]) for r in cypher(graph, queries.GRAPH_FRIENDS)}
    return {"missingInNeo4j": [list(p) for p in sorted(mongo - neo)],
            "extraInNeo4j": [list(p) for p in sorted(neo - mongo)]}


def resync(db, graph, prune=False):
    merged = 0
    rows = ({"low": r["low"], "high": r["high"], "since": r.get("since")}
            for r in db.friendships.find({}, FIELDS))
    for group in batched(rows, 5000):
        result = cypher(graph, queries.SYNC_FRIENDS, write=True, rows=group)
        merged += result[0]["n"] if result else 0
    pruned = 0
    if prune:
        extra = [{"low": a, "high": b} for a, b in friend_differences(db, graph)["extraInNeo4j"]]
        for group in batched(extra, 5000):
            cypher(graph, queries.DELETE_FRIENDS, write=True, rows=group)
        pruned = len(extra)
    return {"merged": merged, "pruned": pruned}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--import-csv")
    parser.add_argument("--prune", action="store_true")
    args = parser.parse_args()
    with connect() as (db, graph):
        if args.import_csv:
            print(f"Nạp {import_csv(db, args.import_csv)} dòng CSV vào friendships")
        print(json.dumps(resync(db, graph, args.prune)))
        diff = friend_differences(db, graph)
        print(json.dumps({k: len(v) for k, v in diff.items()}))
        return int(bool(diff["missingInNeo4j"]))


if __name__ == "__main__":
    raise SystemExit(main())
