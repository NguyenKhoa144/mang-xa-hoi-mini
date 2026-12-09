"""Read the same seeded post on A/B/C, checking the winning plan before timing."""
import os
from contextlib import contextmanager
from pymongo import MongoClient


def shard_names(tree):
    if isinstance(tree, dict):
        if "shardName" in tree:
            yield tree["shardName"]
        for child in tree.values():
            yield from shard_names(child)
    elif isinstance(tree, list):
        for child in tree:
            yield from shard_names(child)


@contextmanager
def open_case(case, config):
    if case != "demo-post":
        raise ValueError("Ví dụ hỗ trợ demo-post. Tạo workload riêng cho Q1–Q5.")
    with MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=8000) as cli:
        db = cli[os.getenv("MONGO_DB","socialdb")]
        hello = cli.admin.command("hello")
        if config == "A" and (hello.get("setName") or hello.get("msg") == "isdbgrid"):
            raise ValueError("A phải kết nối mongod standalone")
        if config != "A" and hello.get("msg") != "isdbgrid":
            raise ValueError("B/C phải kết nối mongos")
        probe = db.posts.find_one({"_id": 1})
        if probe is None:
            raise ValueError("Không có bài mẫu _id=1")
        query = {"_id": 1}
        if config == "B":
            query["authorId"] = probe["authorId"]
        plan = db.command("explain", {"find": "posts", "filter": query},
                          verbosity="queryPlanner")["queryPlanner"]["winningPlan"]
        names = set(shard_names(plan))
        print("Shards trong winningPlan:", sorted(names))
        if config != "A" and len(names) != {"B": 1, "C": 2}[config]:
            raise ValueError("Đường định tuyến không đúng cấu hình; kiểm tra explain")
        def once():
            if db.posts.find_one(query) != probe:
                raise ValueError("Bài trả về thiếu hoặc khác bản kỳ vọng")
        yield once
