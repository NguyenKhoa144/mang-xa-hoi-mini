"""Generate offline or seed a prepared, dedicated MongoDB database via mongos."""
import argparse
from dataclasses import asdict
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path

if __package__:
    from . import generator as gen
else:
    import generator as gen

ROOT = Path(__file__).resolve().parents[1]


def env():
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text().splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key and not key.startswith("#"):
                os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def inputs(size, seed):
    return (("users", gen.users(size)), ("posts", gen.posts(size, seed)),
            ("comments", gen.comments(size, seed)))


def batches(rows, n):
    rows = iter(rows)
    while group := list(islice(rows, n)):
        yield group


def load(db, size, seed, identity, batch_size, grow):
    from pymongo import UpdateOne
    marker = db.tv3_seed
    old = marker.find_one({"_id": "generator"})
    if old is None:
        if any(db[name].find_one({}, {"_id": 1}) for name, _ in inputs(size, seed)):
            raise ValueError("Có dữ liệu chưa gắn bộ sinh. Dùng cụm thí nghiệm riêng.")
    if old and old.get("dataset") != identity:
        prev = old.get("dataset", {})
        levels = list(gen.SIZES)
        valid = (prev.get("format") == identity["format"] and prev.get("seed") == seed
                 and prev.get("size") in levels and
                 levels.index(prev["size"]) < levels.index(identity["size"]))
        if not (grow and valid):
            raise ValueError("Khác cỡ/seed/phiên bản. Tăng cỡ cùng seed cần --grow.")
        result = marker.update_one({"_id": "generator", "dataset": prev},
                                   {"$set": {"dataset": identity}})
        if not result.matched_count:
            raise ValueError("Đang có tác vụ đổi cỡ. Kiểm tra trạng thái rồi chạy lại.")
    marker.update_one({"_id": "generator", "dataset": identity},
                      {"$setOnInsert": {"dataset": identity}}, upsert=True)
    for name, rows in inputs(size, seed):
        for group in batches(rows, batch_size):
            # Every field (including _id and shard key) must agree on a rerun.
            operations = [UpdateOne(row, {"$setOnInsert": row}, upsert=True) for row in group]
            db[name].bulk_write(operations, ordered=False)
        actual = db[name].count_documents({})
        if actual != getattr(size, name):
            raise ValueError(f"{name}: thực tế {actual}, kỳ vọng {getattr(size, name)}")
        print(f"{name}: {actual}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", choices=gen.SIZES, required=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--grow", action="store_true", help="tăng cỡ cùng seed, bảo toàn dữ liệu cỡ nhỏ")
    p.add_argument("--load", action="store_true")
    p.add_argument("--batch", type=int, default=1000)
    p.add_argument("--baseline", action="store_true", help="A: dedicated standalone benchmark DB")
    args = p.parse_args()
    if args.batch < 1:
        p.error("--batch phải dương")
    size = gen.SIZES[args.size]
    identity = {"format": 1, "size": args.size, "seed": args.seed}
    out = ROOT / "seed/out" / f"{args.size}-{args.seed}"
    out.mkdir(parents=True, exist_ok=True)
    edges = gen.friendships(size, args.seed)
    csv_path = out / "friendships.csv"
    gen.write_friends(csv_path, edges)
    preview = {name: list(islice(rows, 3)) for name, rows in inputs(size, args.seed)}
    print(json.dumps({"dataset": identity, "counts": asdict(size), "example": preview,
                      "csv": str(csv_path), "sha256": sha256(csv_path.read_bytes()).hexdigest()},
                     ensure_ascii=False, default=str, indent=2))
    if args.load:
        from pymongo import MongoClient
        from pymongo.write_concern import WriteConcern
        env()
        with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=8000,
                         socketTimeoutMS=60000) as client:
            hello = client.admin.command("hello")
            if args.baseline and (hello.get("msg") == "isdbgrid" or hello.get("setName")):
                raise ValueError("A cần một mongod standalone riêng")
            if not args.baseline and hello.get("msg") != "isdbgrid":
                raise ValueError("Kết nối phải đi qua mongos")
            db = client.get_database(os.getenv("MONGO_DB", "socialdb"),
                                     write_concern=WriteConcern(w="majority", wtimeout=20000))
            load(db, size, args.seed, identity, args.batch, args.grow)


if __name__ == "__main__":
    main()
