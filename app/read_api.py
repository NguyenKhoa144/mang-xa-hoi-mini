"""API đọc TV3 dùng cho đối chiếu tiny, S-42 và đo độ trễ."""
from fastapi import APIRouter, HTTPException, Path, Query, Request
from neo4j import Query as Cypher

from app.graph_replicas import GraphReplicas

router = APIRouter()

FRIENDS = """
MATCH (u:User {userId: $uid})
OPTIONAL MATCH (u)-[:FRIEND]-(f:User)
RETURN collect(DISTINCT f.userId) AS ids
"""
SUGGEST = """
MATCH (u:User {userId: $uid})-[:FRIEND]-(f:User)-[:FRIEND]-(v:User)
WHERE v <> u AND NOT (u)-[:FRIEND]-(v)
RETURN v.userId AS userId, count(DISTINCT f) AS mutual
ORDER BY mutual DESC, userId ASC LIMIT $limit
"""


def graph_rows(graph, statement, **params):
    if isinstance(graph, GraphReplicas):
        return graph.read(statement, params, timeout=5)
    with graph.session() as session:
        return session.run(Cypher(statement, timeout=5), **params).data()


def profile(db, uid):
    record = db.users.find_one({"userId": uid}, {"_id": 0, "userId": 1}, max_time_ms=5000)
    if not record:
        raise HTTPException(404, "Không tìm thấy người dùng trong MongoDB.")


def feed_rows(db, graph, uid, limit):
    profile(db, uid)
    rows = graph_rows(graph, FRIENDS, uid=uid)
    # Kết quả rỗng của collect không phân biệt hồ sơ chưa nạp và người chưa có bạn.
    if not rows or not rows[0]["ids"]:
        if not graph_rows(graph, "MATCH (u:User {userId:$uid}) RETURN u.userId AS id", uid=uid):
            raise HTTPException(409, "Thiếu người dùng bên Neo4j. Kiểm tra bước nạp.")
        return []
    fields = {"_id": 0, "postId": 1, "authorId": 1, "createdAt": 1, "content": 1}
    cursor = db.posts.find({"authorId": {"$in": rows[0]["ids"]},
                            "postId": {"$exists": True}}, fields)
    return list(cursor.sort([("createdAt", -1), ("postId", -1)]).limit(limit).max_time_ms(5000))


def suggest_rows(db, graph, uid, limit):
    profile(db, uid)
    if not graph_rows(graph, "MATCH (u:User {userId:$uid}) RETURN u.userId AS id", uid=uid):
        raise HTTPException(409, "Thiếu người dùng bên Neo4j. Kiểm tra bước nạp.")
    ranked = graph_rows(graph, SUGGEST, uid=uid, limit=limit)
    if not ranked:
        return []
    ids = [r["userId"] for r in ranked]
    cursor = db.users.find({"userId": {"$in": ids}}, {"_id": 0, "username": 1, "userId": 1})
    names = {u["userId"]: u.get("username") for u in cursor.max_time_ms(5000)}
    if any(not names.get(i) for i in ids):
        raise HTTPException(409, "Thiếu hồ sơ MongoDB cho kết quả từ Neo4j.")
    return [dict(r, username=names[r["userId"]]) for r in ranked]


@router.get("/feed/{uid}", tags=["Đối chiếu TV3"], summary="Xem bài viết mới nhất của bạn bè")
def feed(request: Request, uid: int = Path(ge=1, le=2**31-1), limit: int = Query(20, ge=1, le=100)):
    return {"items": feed_rows(request.app.state.db, request.app.state.graph, uid, limit)}


@router.get("/suggestions/{uid}", tags=["Đối chiếu TV3"], summary="Gợi ý kết bạn theo số bạn chung")
def suggestions(request: Request, uid: int = Path(ge=1, le=2**31-1), limit: int = Query(20, ge=1, le=100)):
    return {"items": suggest_rows(request.app.state.db, request.app.state.graph, uid, limit)}
