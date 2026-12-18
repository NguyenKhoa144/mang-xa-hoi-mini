#!/usr/bin/env python3
"""Nạp dữ liệu mẫu đầy đủ (users, posts, comments, friendships + Neo4j) cho cụm 3 node.

Script chạy lại nhiều lần được (idempotent): mặc định nếu collection `users` đã có
dữ liệu thì giữ nguyên và thoát mã 0 (truyền `--reset` để xoá và nạp lại từ đầu).
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from bson.json_util import CANONICAL_JSON_OPTIONS, dumps
from neo4j import GraphDatabase
from pymongo import MongoClient
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from seed.load_neo4j import CYPHER_CONSTRAINT, batched, load_env

HO = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ",
    "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương",
]
DEM = [
    "Minh", "Quốc", "Gia", "Thanh", "Ngọc", "Hoàng", "Anh", "Thảo",
    "Khánh", "Phương", "Đức", "Hải", "Tuấn", "Lan", "Hương",
]
TEN = [
    "An", "Bình", "Chi", "Dũng", "Em", "Giang", "Hà", "Hùng", "Khoa", "Linh",
    "Long", "Mai", "Nam", "Nhi", "Phúc", "Quân", "Trang", "Tú", "Uyên", "Việt",
]

POST_TOPICS = [
    "Sáng nay làm ly cà phê sữa đá rồi bắt đầu ngày mới thật năng suất!",
    "Đang thử nghiệm MongoDB Sharded Cluster kết hợp Neo4j, truy vấn đồ thị chạy rất mượt.",
    "Cuối tuần này có ai đi chạy bộ quanh công viên không nhỉ?",
    "Vừa hoàn thành xong bài lab phân tán dữ liệu trên 3 node, cảm giác thật đã!",
    "Hôm nay trời mát quá, tự thưởng cho mình một tô bún bò nóng hổi.",
    "Đọc lại sách về thiết kế hệ thống phân tán, càng đọc càng thấy nhiều điều hay.",
    "Chụp được tấm hoàng hôn siêu đẹp lúc tan tầm chiều nay.",
    "Ai có gợi ý quán ăn ngon khu trung tâm tối nay không?",
    "Tối nay cày nốt bộ phim đang hot rồi mai lại chiến tiếp deadline.",
    "Chia sẻ chút kinh nghiệm tối ưu index để query bảng tin nhanh hơn gấp nhiều lần.",
    "Cuối cùng cũng cân được bài toán gợi ý bạn bè theo số bạn chung!",
    "Chúc mọi người một tuần mới nhiều sức khỏe và niềm vui nhé!",
]

COMMENT_TEMPLATES = [
    "Quá đỉnh luôn bạn ơi!",
    "Cho mình xin một slot tham gia với nhé.",
    "Nghe hấp dẫn quá, hôm nào rủ mình đi cùng!",
    "Chuẩn bài rồi, chúc mừng bạn nhé!",
    "Bài viết rất hữu ích, cảm ơn bạn đã chia sẻ.",
    "Nhìn xịn thật sự!",
    "Đồng ý hai tay luôn!",
    "Hôm nào rảnh giao lưu cà phê nhé!",
    "Hay quá, để mình thử áp dụng xem sao.",
    "Chúc bạn cuối tuần vui vẻ nha!",
]

SYNC_INDEX = "CREATE INDEX user_mongoId IF NOT EXISTS FOR (u:User) ON (u.mongoId)"
SYNC_USERS = (
    "UNWIND $rows AS r "
    "MERGE (u:User {userId: r.userId}) "
    "SET u.username = r.username, u.mongoId = r.mongoId"
)
CYPHER_FRIENDS = (
    "UNWIND $rows AS r "
    "MATCH (a:User {userId: r.low}), (b:User {userId: r.high}) "
    "MERGE (a)-[f:FRIEND]-(b) "
    "ON CREATE SET f.since = r.since"
)


def unique_names(count: int, rng: random.Random) -> list[str]:
    """Sinh danh sách tên tiếng Việt duy nhất theo thứ tự ngẫu nhiên ổn định."""
    pool = [f"{h} {d} {t}" for h in HO for d in DEM for t in TEN]
    if count > len(pool):
        raise ValueError(f"Số user tối đa cho bộ tên mặc định là {len(pool)}")
    rng.shuffle(pool)
    return pool[:count]


def mongo_id_str(key) -> str:
    """Chuyển `_id` sang chuỗi JSON canonical khớp `sync/sync_service.py`."""
    return dumps(key, json_options=CANONICAL_JSON_OPTIONS, sort_keys=True)


def wait_neo4j(uri: str, user: str, password: str, timeout: int = 60) -> GraphDatabase.driver:
    """Chờ Neo4j sẵn sàng nhận kết nối Bolt và trả về driver."""
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        drv = GraphDatabase.driver(uri, auth=(user, password), connection_timeout=3)
        try:
            drv.verify_connectivity()
            return drv
        except Exception as exc:
            last_err = exc
            drv.close()
            time.sleep(2)
    raise RuntimeError(f"Neo4j chưa sẵn sàng tại {uri}: {last_err}")


def print_counts(db, session, prefix: str) -> None:
    u = db.users.count_documents({})
    p = db.posts.count_documents({})
    c = db.comments.count_documents({})
    f = db.friendships.count_documents({})
    nu = session.run("MATCH (u:User) RETURN count(u) AS n").single()["n"]
    nf = session.run("MATCH ()-[f:FRIEND]->() RETURN count(f) AS n").single()["n"]
    print(
        f"{prefix} MongoDB: users={u}, posts={p}, comments={c}, friendships={f} "
        f"| Neo4j: User={nu}, FRIEND={nf}"
    )


def build_friend_edges(n_users: int, rng: random.Random) -> list[tuple[int, int]]:
    """Tạo đồ thị bạn bè gồm 5 cộng đồng, hub users (1..3), cầu nối và user cô lập."""
    edges: set[tuple[int, int]] = set()

    def add_edge(a: int, b: int) -> None:
        if a != b and 1 <= a <= n_users and 1 <= b <= n_users:
            edges.add((min(a, b), max(a, b)))

    active_end = max(1, n_users - 3) if n_users >= 10 else n_users

    # Hub users 1, 2, 3 để feed và /graph/most-friends có dữ liệu phong phú
    for f in range(2, min(22, active_end + 1)):
        add_edge(1, f)
    for f in range(3, min(26, active_end + 1)):
        add_edge(2, f)
    for f in range(4, min(20, active_end + 1)):
        add_edge(3, f)

    comm_size = max(5, active_end // 5)
    communities: list[list[int]] = []
    start = 1
    while start <= active_end:
        end = min(active_end, start + comm_size - 1)
        if active_end - end < 4:
            end = active_end
        communities.append(list(range(start, end + 1)))
        start = end + 1

    for members in communities:
        m = len(members)
        if m < 2:
            continue
        for i in range(m):
            add_edge(members[i], members[(i + 1) % m])
            if m > 3:
                add_edge(members[i], members[(i + 2) % m])
        extra = min(75, m * 3)
        for _ in range(extra):
            a, b = rng.sample(members, 2)
            add_edge(a, b)

    bridges = [
        (15, 31), (25, 45), (40, 61), (55, 75),
        (70, 91), (85, 100), (88, 105), (102, 121),
        (115, 135), (12, 62), (35, 95), (65, 125),
    ]
    for a, b in bridges:
        if a <= active_end and b <= active_end:
            add_edge(a, b)
    for idx in range(len(communities) - 1):
        add_edge(communities[idx][-1], communities[idx + 1][0])

    return sorted(edges)


def seed_all(args: argparse.Namespace) -> int:
    rng = random.Random(args.seed)
    now = datetime.now(UTC)

    with MongoClient(args.mongo_uri, serverSelectionTimeoutMS=10000, tz_aware=True) as mongo:
        db = mongo.get_database(args.mongo_db, write_concern=WriteConcern("majority"))
        with wait_neo4j(args.neo4j_uri, args.neo4j_user, args.neo4j_password) as drv:
            with drv.session() as session:
                session.run(CYPHER_CONSTRAINT).consume()
                session.run(SYNC_INDEX).consume()

                existing_users = db.users.count_documents({})
                if existing_users > 0 and not args.reset:
                    print_counts(db, session, ">> DB đã có dữ liệu, bỏ qua (dùng --reset để nạp lại) |")
                    return 0

                if args.reset:
                    for coll in ("users", "posts", "comments", "friendships", "sync_checkpoints"):
                        db[coll].delete_many({})
                    session.run("MATCH (n) DETACH DELETE n").consume()

                # 1. Users
                names = unique_names(args.users, rng)
                user_docs = [{"userId": uid, "username": names[uid - 1]} for uid in range(1, args.users + 1)]
                db.users.insert_many(user_docs)

                # 2. Posts (~3 bài/user, dùng postId số nguyên tương thích cả app.main & app.minisocial)
                post_docs: list[dict] = []
                post_meta: list[tuple[int, int, datetime]] = []
                next_pid = 1
                for uid in range(1, args.users + 1):
                    k = rng.choice([2, 3, 3, 4])
                    for j in range(k):
                        pid = next_pid
                        next_pid += 1
                        created_at = now - timedelta(
                            days=rng.randint(0, 29),
                            hours=rng.randint(0, 23),
                            minutes=rng.randint(0, 59),
                            seconds=rng.randint(0, 59),
                        )
                        content = f"{rng.choice(POST_TOPICS)} [{names[uid - 1]} #{j + 1}]"
                        post_docs.append({
                            "_id": pid,
                            "postId": pid,
                            "authorId": uid,
                            "content": content,
                            "createdAt": created_at,
                        })
                        post_meta.append((pid, uid, created_at))

                for batch in batched(post_docs, 200):
                    db.posts.insert_many(batch)

                # 3. Comments (~2 bình luận/bài, commentId & postId số nguyên)
                comment_docs: list[dict] = []
                next_cid = 1
                for idx, (pid, author_id, p_time) in enumerate(post_meta):
                    c_count = 4 if idx == 0 else rng.choice([1, 2, 2, 3])
                    for c_idx in range(c_count):
                        cid = next_cid
                        next_cid += 1
                        commenter = rng.randint(1, args.users)
                        if commenter == author_id and args.users > 1:
                            commenter = (commenter % args.users) + 1
                        c_time = min(now, p_time + timedelta(minutes=rng.randint(1, 300) + c_idx * 5))
                        comment_docs.append({
                            "_id": cid,
                            "commentId": cid,
                            "postId": pid,
                            "authorId": commenter,
                            "content": f"{rng.choice(COMMENT_TEMPLATES)} (phản hồi #{c_idx + 1})",
                            "createdAt": c_time,
                        })

                for batch in batched(comment_docs, 300):
                    db.comments.insert_many(batch)

                # 4. Neo4j User nodes + sync checkpoint (khớp định dạng sync/sync_service.py)
                anchor = db.command(
                    "find", "users", limit=1, singleBatch=True, projection={"_id": 1},
                    readConcern={"level": "majority"},
                )["operationTime"]
                users_maj = db.users.with_options(read_concern=ReadConcern("majority"))
                for batch in batched(users_maj.find({}, {"userId": 1, "username": 1}), 500):
                    rows = [
                        {
                            "userId": u["userId"],
                            "username": u.get("username"),
                            "mongoId": mongo_id_str(u["_id"]),
                        }
                        for u in batch
                    ]
                    session.execute_write(lambda tx, r=rows: tx.run(SYNC_USERS, rows=r).consume())
                db.sync_checkpoints.replace_one({"_id": "users"}, {"at": anchor}, upsert=True)

                # 5. MongoDB friendships (nguồn gốc) + Neo4j FRIEND edges
                edges = build_friend_edges(args.users, rng)
                friend_docs = []
                edge_rows = []
                for a, b in edges:
                    since_dt = now - timedelta(days=rng.randint(1, 180))
                    friend_docs.append({"_id": f"{a}-{b}", "low": a, "high": b, "since": since_dt})
                    edge_rows.append({"low": a, "high": b, "since": since_dt})

                for batch in batched(friend_docs, 250):
                    db.friendships.insert_many(batch)
                for batch in batched(edge_rows, 250):
                    session.execute_write(lambda tx, r=batch: tx.run(CYPHER_FRIENDS, rows=r).consume())

                print_counts(db, session, "== Đã nạp dữ liệu mẫu thành công |")
                if post_meta:
                    print(f"   Bài viết mẫu để thử comments: postId={post_meta[0][0]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_env(ROOT / ".env")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--users", type=int, default=150, help="Số user mẫu (mặc định 150)")
    ap.add_argument("--seed", type=int, default=2026, help="Random seed cố định (mặc định 2026)")
    ap.add_argument("--reset", action="store_true", help="Xoá dữ liệu hiện có trước khi nạp lại")
    ap.add_argument("--mongo-uri", default=os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017"))
    ap.add_argument("--mongo-db", default=os.getenv("MONGO_DB", "socialdb"))
    ap.add_argument("--neo4j-uri", default=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"))
    ap.add_argument("--neo4j-user", default=os.getenv("NEO4J_USER", "neo4j"))
    ap.add_argument("--neo4j-password", default=os.getenv("NEO4J_PASSWORD", "doi_mat_khau_nay"))
    args = ap.parse_args(argv)
    return seed_all(args)


if __name__ == "__main__":
    raise SystemExit(main())
