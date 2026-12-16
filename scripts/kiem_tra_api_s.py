"""Đối chiếu hai API đang chạy trên máy này với dữ liệu S-42 của nhóm."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from seed.generator import SIZES, friendships, posts, users


def get_items(route, uid):
    with urlopen(f"http://127.0.0.1:8000/{route}/{uid}?limit=20", timeout=30) as response:
        return json.load(response)["items"]


def check(fetch=get_items):
    size = SIZES["S"]
    names = {u["userId"]: u["username"] for u in users(size)}
    graph = defaultdict(set)
    for a, b in friendships(size, 42):
        graph[a].add(b)
        graph[b].add(a)
    newest = sorted(posts(size, 42), key=lambda p: (p["createdAt"], p["postId"]), reverse=True)
    for uid in (1, 42, 1000):
        expected = [(p["postId"], p["authorId"]) for p in newest if p["authorId"] in graph[uid]][:20]
        actual = [(p["postId"], p["authorId"]) for p in fetch("feed", uid)]
        if actual != expected:
            raise ValueError(f"Bảng tin {uid} khác bộ S-42. Kiểm tra bộ dữ liệu và thứ tự sắp xếp.")
        counts = Counter(v for friend in graph[uid] for v in graph[friend]
                         if v != uid and v not in graph[uid])
        best = sorted(counts, key=lambda v: (-counts[v], v))[:20]
        ranked = [(v, counts[v], names[v]) for v in best]
        returned = [(r["userId"], r["mutual"], r["username"]) for r in fetch("suggestions", uid)]
        if ranked != returned:
            raise ValueError(f"Gợi ý cho {uid} khác bộ S-42. Kiểm tra FRIEND và username.")
        print(f"PASS userId={uid} feed={len(actual)} suggestions={len(returned)}")


if __name__ == "__main__":
    check()
