"""Giao diện và API chỉ đọc. Chạy từ gốc bằng python -m uvicorn app.minisocial:app."""
import os
from pathlib import Path as FilePath
from contextlib import asynccontextmanager, ExitStack
from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from neo4j import GraphDatabase, Query as Cypher
from neo4j.exceptions import DriverError, Neo4jError
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from seed.run import env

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


@asynccontextmanager
async def connect(app):
    env()
    with ExitStack() as stack:
        mongo = stack.enter_context(MongoClient(os.environ["MONGO_URI"],
                                    serverSelectionTimeoutMS=5000, socketTimeoutMS=8000, tz_aware=True))
        app.state.db = mongo[os.getenv("MONGO_DB", "socialdb")]
        app.state.graph = stack.enter_context(GraphDatabase.driver(
            os.environ["NEO4J_URI"], auth=(os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
            connection_timeout=4, connection_acquisition_timeout=6))
        yield


app = FastAPI(title="Mạng xã hội mini • Nhóm 06", lifespan=connect,
              description="[Mở trang bảng tin](/) · Tài liệu các truy vấn chỉ đọc.")
WEB = FilePath(__file__).resolve().parent / "web"
app.mount("/ui", StaticFiles(directory=WEB), name="ui")


@app.get("/", include_in_schema=False)
def homepage():
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(DriverError)
@app.exception_handler(Neo4jError)
@app.exception_handler(PyMongoError)
async def unavailable(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Truy vấn CSDL thất bại. Kiểm tra dịch vụ, quyền và kết nối.",
                                                  "error": type(exc).__name__})


@app.get("/feed/{uid}", tags=["Bảng tin"], summary="Xem bài viết mới nhất của bạn bè")
def feed(request: Request, uid: int = Path(ge=1, le=2**31-1), limit: int = Query(20, ge=1, le=100)):
    return {"items": feed_rows(request.app.state.db, request.app.state.graph, uid, limit)}


@app.get("/suggestions/{uid}", tags=["Kết nối"], summary="Gợi ý kết bạn theo số bạn chung")
def suggestions(request: Request, uid: int = Path(ge=1, le=2**31-1), limit: int = Query(20, ge=1, le=100)):
    return {"items": suggest_rows(request.app.state.db, request.app.state.graph, uid, limit)}


@app.get("/posts/{post_id}/comments", tags=["Bảng tin"], summary="Xem bình luận của một bài viết")
def comments(request: Request, post_id: int = Path(ge=1, le=2**31-1),
             limit: int = Query(20, ge=1, le=100)):
    fields = {"_id": 0, "commentId": 1, "authorId": 1, "content": 1, "createdAt": 1}
    rows = request.app.state.db.comments.find({"postId": post_id}, fields)
    return {"items": list(rows.sort([("createdAt", 1), ("commentId", 1)]).limit(limit).max_time_ms(5000))}
