#!/usr/bin/env python3
"""GĐ3 (TV1) — Nạp User + FRIEND vào Neo4j theo lô (UNWIND), chạy lại nhiều lần được (MERGE).

Nguồn dữ liệu:
  * User:   mặc định đọc từ MongoDB (collection `users`, trường userId, username) vì MongoDB là nguồn gốc;
            hoặc từ CSV (--users-csv, cột userId,username).
  * FRIEND: CSV (--friends-csv), mỗi dòng một cặp bạn; tên cột mặc định userId1,userId2
            (đổi bằng --friend-cols). Cột `since` (nếu có) được lưu lên cạnh.

Quy ước: FRIEND là quan hệ vô hướng, lưu đúng 1 cạnh cho mỗi cặp theo chiều userId nhỏ -> lớn;
truy vấn dùng mẫu không chiều (a)-[:FRIEND]-(b). Cặp trùng và tự kết bạn bị bỏ.

Ví dụ:
  python seed/load_neo4j.py --friends-csv seed/out/friendships.csv
  python seed/load_neo4j.py --users-csv seed/out/users.csv --friends-csv seed/out/friendships.csv --batch 5000
Cấu hình kết nối đọc từ .env (MONGO_URI, MONGO_DB, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD).
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from collections.abc import Iterable, Iterator
from pathlib import Path

from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parent.parent

CYPHER_CONSTRAINT = (
    "CREATE CONSTRAINT user_userId_unique IF NOT EXISTS "
    "FOR (u:User) REQUIRE u.userId IS UNIQUE"
)
CYPHER_USERS = (
    "UNWIND $rows AS r "
    "MERGE (u:User {userId: r.userId}) "
    "SET u.username = r.username"
)
# MATCH trước rồi MERGE cạnh: cặp nào thiếu User thì bị bỏ qua (không tạo node rỗng).
CYPHER_FRIENDS = (
    "UNWIND $rows AS r "
    "MATCH (a:User {userId: r.a}) MATCH (b:User {userId: r.b}) "
    "MERGE (a)-[f:FRIEND]->(b) "
    "ON CREATE SET f.since = r.since "
    "RETURN count(f) AS n"
)


def load_env(path: Path) -> None:
    """Đọc .env đơn giản (KEY=VALUE), không ghi đè biến môi trường đã có."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def batched(it: Iterable[dict], size: int) -> Iterator[list[dict]]:
    buf: list[dict] = []
    for x in it:
        buf.append(x)
        if len(buf) >= size:
            yield buf
            buf = []
    if buf:
        yield buf


def users_from_mongo(uri: str, db: str) -> Iterator[dict]:
    from pymongo import MongoClient

    with MongoClient(uri, serverSelectionTimeoutMS=10000) as cli:
        cur = cli[db].users.find({}, {"_id": 0, "userId": 1, "username": 1}).sort("userId", 1)
        for d in cur:
            if "userId" in d:
                yield {"userId": int(d["userId"]), "username": d.get("username")}


def users_from_csv(path: Path) -> Iterator[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yield {"userId": int(row["userId"]), "username": row.get("username")}


def friends_from_csv(path: Path, c1: str, c2: str, stats: dict) -> Iterator[dict]:
    seen: set[tuple[int, int]] = set()
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stats["read"] += 1
            a, b = int(row[c1]), int(row[c2])
            if a == b:
                stats["self"] += 1
                continue
            a, b = (a, b) if a < b else (b, a)
            if (a, b) in seen:
                stats["dup"] += 1
                continue
            seen.add((a, b))
            yield {"a": a, "b": b, "since": row.get("since") or None}


def run_batches(session, query: str, rows: Iterable[dict], size: int, label: str) -> int:
    total, t0 = 0, time.perf_counter()
    for i, batch in enumerate(batched(rows, size), 1):
        def apply(tx):
            result = tx.run(query, rows=batch)
            if query == CYPHER_FRIENDS:
                matched = result.single(strict=True)["n"]
                if matched != len(batch):
                    raise ValueError(f"Lô {i}: {matched}/{len(batch)} cặp có đủ hai User; kiểm tra CSV/User.")
            else:
                result.consume()
        session.execute_write(apply)
        total += len(batch)
        if i % 10 == 0:
            print(f"   {label}: {total:,} dòng ({time.perf_counter() - t0:.1f}s)", flush=True)
    print(f"   {label}: xong {total:,} dòng trong {time.perf_counter() - t0:.1f}s", flush=True)
    return total


def main(argv: list[str] | None = None) -> int:
    load_env(ROOT / ".env")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--users-csv", type=Path, help="CSV userId,username (bỏ trống = đọc từ MongoDB)")
    ap.add_argument("--friends-csv", type=Path, required=True, help="CSV các cặp bạn")
    ap.add_argument("--friend-cols", default="userId1,userId2", help="tên 2 cột id trong friends CSV")
    ap.add_argument("--batch", type=int, default=5000, help="số dòng mỗi lô UNWIND (mặc định 5000)")
    ap.add_argument("--mongo-uri", default=os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    ap.add_argument("--mongo-db", default=os.getenv("MONGO_DB", "socialdb"))
    ap.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "bolt://localhost:7687"))
    ap.add_argument("--neo4j-user", default=os.getenv("NEO4J_USER", "neo4j"))
    ap.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD"))
    a = ap.parse_args(argv)
    if a.batch <= 0:
        ap.error("--batch phải dương")
    if not a.neo4j_password:
        ap.error("thiếu NEO4J_PASSWORD (đặt trong .env hoặc --neo4j-password)")
    c1, c2 = [c.strip() for c in a.friend_cols.split(",")]

    t0 = time.perf_counter()
    with GraphDatabase.driver(a.neo4j_uri, auth=(a.neo4j_user, a.neo4j_password)) as drv:
        drv.verify_connectivity()
        with drv.session() as s:
            s.run(CYPHER_CONSTRAINT).consume()
            src = f"CSV {a.users_csv}" if a.users_csv else f"MongoDB {a.mongo_db}.users"
            print(f">> Nạp User từ {src} (lô {a.batch})")
            users = users_from_csv(a.users_csv) if a.users_csv else users_from_mongo(a.mongo_uri, a.mongo_db)
            n_users = run_batches(s, CYPHER_USERS, users, a.batch, "User")

            print(f">> Nạp FRIEND từ {a.friends_csv}")
            st = {"read": 0, "self": 0, "dup": 0}
            n_pairs = run_batches(s, CYPHER_FRIENDS, friends_from_csv(a.friends_csv, c1, c2, st), a.batch, "FRIEND")
            print(f"   đọc {st['read']:,} dòng, bỏ {st['self']:,} tự kết bạn, {st['dup']:,} cặp trùng -> {n_pairs:,} cặp")

            nu = s.run("MATCH (u:User) RETURN count(u) AS n").single()["n"]
            nf = s.run("MATCH ()-[f:FRIEND]->() RETURN count(f) AS n").single()["n"]
    print(f"== Neo4j hiện có {nu:,} User, {nf:,} FRIEND. Tổng thời gian {time.perf_counter() - t0:.1f}s")
    if n_users == 0:
        print("!! Không có User nào được nạp — kiểm tra nguồn dữ liệu", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
