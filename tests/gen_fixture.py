#!/usr/bin/env python3
"""Sinh dữ liệu NHỎ chỉ để kiểm thử load_neo4j.py (không thay bộ sinh dữ liệu của TV3).
Ghi users vào MongoDB (w:majority) và friendships ra CSV. Có cố ý chèn cặp trùng, đảo chiều, tự kết bạn."""
import csv
import os
import random
import sys

from pymongo import MongoClient, UpdateOne

n_users, n_pairs, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
if n_users < 1 or not 0 <= n_pairs <= n_users * (n_users - 1) // 2:
    sys.exit("Số user/cặp không hợp lệ; vượt số cặp phân biệt có thể sinh.")
uri = os.getenv("MONGO_URI", "mongodb://localhost:27017"); db = os.getenv("MONGO_DB", "socialdb")
rnd = random.Random(42)
with MongoClient(uri) as cli:
    ops = [UpdateOne({"userId": i}, {"$set": {"userId": i, "username": f"user{i:06d}"}}, upsert=True)
           for i in range(1, n_users + 1)]
    cli[db].get_collection("users").bulk_write(ops, ordered=False)
pairs = set()
while len(pairs) < n_pairs:
    a, b = rnd.randint(1, n_users), rnd.randint(1, n_users)
    if a != b: pairs.add((min(a, b), max(a, b)))
rows = [(a, b) for a, b in pairs] + [(b, a) for a, b in list(pairs)[:50]] + [(7, 7), (9, 9)]
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["userId1", "userId2", "since"])
    for a, b in rows: w.writerow([a, b, "2026-12-01"])
print(f"fixture: {n_users} users -> MongoDB, {len(rows)} dòng friendships -> {out} ({n_pairs} cặp hợp lệ)")
