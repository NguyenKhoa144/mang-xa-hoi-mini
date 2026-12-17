"""Đo độ trễ API ghép hai CSDL và độ trễ ghi theo write concern trên cụm đang chạy.

Chạy API trước (python -m uvicorn app.minisocial:app --port 8000), cụm đã nạp S-42.
python benchmark/do_tich_hop.py [--url http://127.0.0.1:8000] [--out benchmark/results]
Mỗi phép: 5 lượt làm nóng rồi 30 lượt đo cho từng userId 1, 42, 1000 (90 mẫu).
Ghi: 5 lượt làm nóng rồi 90 lần insert_one vào collection tạm bench_writes, xoá sau khi đo.
"""
import argparse
import csv
import json
import os
import platform
import sys
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.request import urlopen

from pymongo import MongoClient
from pymongo.write_concern import WriteConcern

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from seed.run import env  # noqa: E402

USERS = (1, 42, 1000)
WARMUP, RUNS = 5, 30


def stats(samples):
    s = sorted(samples)
    return {"n": len(s), "median_ms": round(median(s), 3), "p95_ms": round(s[int(0.95 * len(s)) - 1], 3)}


def timed(fn):
    start = perf_counter()
    fn()
    return (perf_counter() - start) * 1000


def http_case(url, path):
    samples = []
    for uid in USERS:
        target = url.rstrip("/") + path.format(uid=uid)
        def call():
            with urlopen(target, timeout=10) as r:
                if not json.load(r)["items"]:
                    raise ValueError(f"{target} trả rỗng")
        for i in range(WARMUP + RUNS):
            t = timed(call)
            if i >= WARMUP:
                samples.append(t)
    return stats(samples)


def write_case(db, w):
    coll = db.get_collection("bench_writes", write_concern=WriteConcern(w=w))
    samples = []
    for i in range(WARMUP + RUNS * len(USERS)):
        t = timed(lambda: coll.insert_one({"w": str(w), "i": i}))
        if i >= WARMUP:
            samples.append(t)
    return stats(samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default=str(ROOT / "benchmark/results"))
    args = parser.parse_args()
    env()
    rows = {"feed": http_case(args.url, "/feed/{uid}"),
            "suggestions": http_case(args.url, "/suggestions/{uid}")}
    with MongoClient(os.environ["MONGO_URI"]) as client:
        db = client[os.getenv("MONGO_DB", "socialdb")]
        db.bench_writes.drop()
        try:
            rows["insert_w1"] = write_case(db, 1)
            rows["insert_wmajority"] = write_case(db, "majority")
        finally:
            db.bench_writes.drop()
        info = {"server": client.server_info()["version"], "mongos": len(client.nodes) or 1}
    out = Path(args.out) / ("tich-hop-" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    with (out / "summary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case", "n", "median_ms", "p95_ms"])
        for k, v in rows.items():
            w.writerow([k, v["n"], v["median_ms"], v["p95_ms"]])
    meta = {**info, "python": platform.python_version(), "host": platform.platform(), "users": USERS}
    (out / "env.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({"out": str(out), **rows}, indent=2))


if __name__ == "__main__":
    main()
