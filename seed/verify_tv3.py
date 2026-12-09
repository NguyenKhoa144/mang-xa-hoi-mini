"""Read-only checks on a quiescent benchmark dataset; failures exit nonzero."""
import argparse
import os
from pymongo import MongoClient
from neo4j import GraphDatabase
import generator as gen
from run import env


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=gen.SIZES, required=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--distribution", action="store_true", help="T5 only, using a monitoring URI")
    args = p.parse_args()
    env()
    size = gen.SIZES[args.size]
    dbname = os.getenv("MONGO_DB", "socialdb")
    uri = os.environ.get("TV3_MONITOR_URI") if args.distribution else None
    errors = []
    def check(label, ok, detail):
        print("PASS" if ok else "FAIL", label, detail)
        if not ok:
            errors.append(label)
    with MongoClient(uri or os.environ["MONGO_URI"], serverSelectionTimeoutMS=8000) as cli:
        if cli.admin.command("hello").get("msg") != "isdbgrid":
            raise SystemExit("Cần kết nối mongos.")
        db = cli[dbname]
        if args.distribution:
            rows = list(cli.admin.aggregate([{"$shardedDataDistribution": {}},
                {"$match": {"ns": {"$in": [f"{dbname}.posts", f"{dbname}.comments"]}}}]))
            by_ns = {row["ns"]: row["shards"] for row in rows}
            for name in ("posts", "comments"):
                counts = {s["shardName"]: s["numOwnedDocuments"]
                          for s in by_ns.get(f"{dbname}.{name}", [])}
                total = sum(counts.values())
                ok = (set(counts) == {"rsA", "rsB"} and total == getattr(size, name)
                      and all(.35 <= n / total <= .65 for n in counts.values()))
                check("T5/" + name, ok, counts)
        else:
            for name in ("users", "posts", "comments"):
                n = db[name].count_documents({})
                check("T4/" + name, n == getattr(size, name), n)
            mongo = [(u.get("userId"), u.get("username")) for u in
                     db.users.find({}, {"userId": 1, "username": 1})]
            expected = {(u["userId"], u["username"]) for u in gen.users(size)}
            check("T4/users-schema", set(mongo) == expected, len(expected))
            with GraphDatabase.driver(os.environ["NEO4J_URI"],
                      auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])) as graph:
                with graph.session() as session:
                    people = [tuple(r.values()) for r in session.run(
                        "MATCH (u:User) RETURN u.userId,u.username")]
                    diff = set(people) ^ set(mongo)
                    check("T6", not diff and len(people) == len(mongo) == len(expected),
                          f"neo4j={len(people)}, mongo={len(mongo)}, lệch={len(diff)}, mẫu={list(diff)[:3]}")
                    pairs = [tuple(r.values()) for r in session.run(
                        "MATCH (a)-[:FRIEND]->(b) RETURN a.userId,b.userId")]
                    wanted = set(gen.friendships(size, args.seed))
                    check("T4/FRIEND", len(pairs) == len(wanted) and set(pairs) == wanted,
                          f"thực={len(pairs)}, thiếu/thừa={len(set(pairs)^wanted)}")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
