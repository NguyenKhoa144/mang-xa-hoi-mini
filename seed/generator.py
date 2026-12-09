"""Synthetic social data shared by the seed runner and its offline tests."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
import random
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Size:
    users: int
    posts: int
    comments: int
    friends: int


SIZES = {"tiny": Size(6, 12, 24, 6),
         "S": Size(1000, 10000, 20000, 5000),
         "M": Size(10000, 500000, 1000000, 50000)}
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def users(size):
    for uid in range(1, size.users + 1):
        yield {"_id": uid, "userId": uid, "username": f"user{uid:06d}"}


def active_size(index, field):
    # Preserve the complete smaller dataset when growing tiny -> S -> M.
    return next(s for s in SIZES.values() if index <= getattr(s, field))


def posts(size, seed):
    rng = random.Random(seed)
    for pid in range(1, size.posts + 1):
        yield {"_id": pid, "postId": pid, "authorId": rng.randint(1, active_size(pid, "posts").users),
               "content": f"Bài viết {pid}", "createdAt": START + timedelta(seconds=pid)}


def comments(size, seed):
    rng = random.Random(seed + 1)
    for cid in range(1, size.comments + 1):
        scope = active_size(cid, "comments")
        pid = rng.randint(1, scope.posts)
        yield {"_id": cid, "commentId": cid, "postId": pid,
               "authorId": rng.randint(1, scope.users), "content": f"Bình luận {cid}",
               "createdAt": START + timedelta(seconds=pid + cid)}


def friendships(size, seed):
    edges = {(1, 2), (1, 3), (2, 4), (3, 5), (4, 6), (5, 6)}
    rng = random.Random(seed + 2)
    for level in (SIZES["S"], SIZES["M"]):
        if level.users > size.users:
            break
        while len(edges) < level.friends:
            limit = max(1, level.users // 100) if rng.random() < 0.30 else level.users
            a, b = rng.randint(1, limit), rng.randint(1, level.users)
            if a != b:
                edges.add((min(a, b), max(a, b)))
    return sorted(edges)


def write_friends(path: Path, pairs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent,
                            delete=False) as handle:
        tmp = Path(handle.name)
        try:
            writer = csv.writer(handle)
            writer.writerow(["userId1", "userId2"])
            writer.writerows(pairs)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)
