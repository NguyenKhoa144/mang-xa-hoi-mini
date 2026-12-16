"""Đọc cụm S-42, tạo MongoDB cục bộ tạm thời bằng Docker, chạy bộ đo gốc của nhóm."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from seed.run import env
from seed.generator import SIZES, posts


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, cwd=ROOT).strip()


def check_source(uri, name, local=False):
    with MongoClient(uri, serverSelectionTimeoutMS=6000, socketTimeoutMS=20000) as client:
        info = client.admin.command("hello")
        if local and (info.get("msg") == "isdbgrid" or info.get("setName")):
            raise ValueError("Máy A phải là mongod độc lập")
        if not local and info.get("msg") != "isdbgrid":
            raise ValueError("MONGO_URI phải trỏ tới mongos")
        db = client[name]
        marker = db.tv3_seed.find_one({"_id":"generator"})
        if not marker or marker.get("dataset") != {"format":1,"size":"S","seed":42}:
            raise ValueError("Cần bộ S-42 đã nạp bằng seed/run.py")
        for collection in ("users","posts","comments"):
            if db[collection].count_documents({}) != getattr(SIZES["S"], collection):
                raise ValueError("Sai số lượng " + collection + ". Tạm dừng các thao tác ghi rồi kiểm tra lại.")
        expected = next(posts(SIZES["S"], 42))
        expected["createdAt"] = expected["createdAt"].replace(tzinfo=None)
        if list(db.posts.find({"_id":1}).limit(2)) != [expected]:
            raise ValueError("Bài _id=1 không khớp bộ S-42")
        if local:
            db.posts.create_index([("authorId", 1), ("createdAt", -1)], name="ix_author_created")
            db.posts.create_index([("authorId","hashed")], name="authorId_hashed")
        keys = [list(idx["key"].items()) for idx in db.posts.list_indexes()]
        for needed in [[("_id",1)],[("authorId",1),("createdAt",-1)],[("authorId","hashed")]]:
            if needed not in keys:
                raise ValueError("Thiếu index posts " + str(needed))
        return {"version": client.server_info()["version"], "post_indexes":keys}


def main():
    env()
    cluster = os.environ["MONGO_URI"]
    database = os.getenv("MONGO_DB", "socialdb")
    remote_info = check_source(cluster, database)
    out = ROOT / "benchmark/results" / ("abc-" + uuid4().hex[:12])
    out.mkdir(parents=True)
    print("Thư mục đợt đo:", out, flush=True)
    cid = docker("run", "-d", "--rm", "-p","127.0.0.1::27017", "mongo:8.0",
                 "mongod", "--bind_ip_all", "--wiredTigerCacheSizeGB", "0.25")
    try:
        endpoint = docker("port", cid, "27017/tcp")
        if not endpoint.startswith("127.0.0.1:") or not endpoint.split(":")[1].isdigit():
            raise RuntimeError("Không nhận được cổng thử nghiệm nội bộ")
        local = "mongodb://" + endpoint
        with MongoClient(local, serverSelectionTimeoutMS=1000) as client:
            for _ in range(45):
                try:
                    client.admin.command("ping")
                    break
                except ServerSelectionTimeoutError:
                    time.sleep(.5)
            else:
                raise RuntimeError("MongoDB cục bộ chưa sẵn sàng")
        local_env = dict(os.environ, MONGO_URI=local, MONGO_DB="baseline_s42")
        subprocess.run([sys.executable,"seed/run.py","--size","S","--seed","42","--load","--baseline"],
                       cwd=ROOT, env=local_env, check=True)
        local_info = check_source(local,"baseline_s42", local=True)
        (out/"servers.json").write_text(json.dumps({"A":local_info,"BC":remote_info},indent=2))
        runs = []
        for label in "ABC":
            command = [sys.executable,"benchmark/measure.py","--workload","benchmark/example_read.py",
                       "--case","demo-post","--config",label,"--dataset","S-42","--note",out.name]
            res = subprocess.run(command, cwd=ROOT, env=local_env if label=="A" else os.environ,
                                 text=True, stdout=subprocess.PIPE)
            print(res.stdout, flush=True)
            (out/(label+".log")).write_text(res.stdout, encoding="utf-8")
            res.check_returncode()
            folder = Path(next(line[5:] for line in res.stdout.splitlines() if line.startswith("Run: ")))
            if not (folder/"bench.csv").is_file():
                raise RuntimeError("Thiếu dữ liệu " + label)
            runs.append(folder)
        subprocess.run([sys.executable,"benchmark/collect.py",*runs,"--out",out/"summary"],
                       cwd=ROOT,check=True)
        print("Bảng và biểu đồ:", out/"summary")
        print((out/"summary/bench.csv").read_text())
    finally:
        # Chỉ dừng container tạm mà lệnh docker run trên vừa tạo.
        docker("stop", cid)


if __name__ == "__main__":
    main()
