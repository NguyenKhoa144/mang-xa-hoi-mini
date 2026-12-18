from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from bson import ObjectId
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel, Field, StringConstraints
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.cypher import queries
from app.storage import connect, cypher

UserId = Annotated[int, Path(gt=0, le=2**63 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
USER_FIELDS = {"_id": 0, "userId": 1, "username": 1}
MESSAGE_FIELDS = {"authorId": 1, "content": 1, "createdAt": 1, "postId": 1}
DELETED_USER = "Người dùng đã xoá"


class Profile(BaseModel):
    username: Username


class Message(BaseModel):
    authorId: Annotated[int, Field(gt=0, le=2**63 - 1)]
    content: Content


@asynccontextmanager
async def lifespan(api):
    with connect() as (db, graph):
        api.state.db, api.state.graph = db, graph
        yield


app = FastAPI(title="Mạng xã hội mini", lifespan=lifespan)


def db_from(request: Request):
    return request.app.state.db


def graph_from(request: Request):
    return request.app.state.graph


DB = Annotated[object, Depends(db_from)]
Graph = Annotated[object, Depends(graph_from)]


@app.exception_handler(DuplicateKeyError)
async def duplicate_user(request, exc):
    return JSONResponse(status_code=409, content={"detail": "userId hoặc username đã tồn tại"})


@app.exception_handler(DriverError)
@app.exception_handler(Neo4jError)
async def graph_error(request, exc):
    if isinstance(exc, Neo4jError) and exc.code.startswith("Neo.ClientError.Statement."):
        raise exc
    return JSONResponse(status_code=503, content={"detail": "Neo4j tạm thời không khả dụng"})


@app.exception_handler(PyMongoError)
async def mongo_error(request, exc):
    return JSONResponse(status_code=503, content={"detail": "MongoDB tạm thời không khả dụng"})


def friendship_id(low, high):
    return f"{low}-{high}"


def profile(db, user_id):
    user = db.users.find_one({"userId": user_id}, USER_FIELDS)
    if user is None:
        raise HTTPException(404, "Không tìm thấy người dùng")
    return user


def public_messages(db, rows, id_field):
    rows = list(rows)
    ids = {row["authorId"] for row in rows}
    authors = {
        user["userId"]: user.get("username")
        for user in db.users.find({"userId": {"$in": list(ids)}}, USER_FIELDS)
    } if ids else {}
    for row in rows:
        key = row.pop("_id")
        row[id_field] = str(row.get(id_field, key))
        row["authorName"] = authors.get(row["authorId"]) or DELETED_USER
    return rows


def posts_by(db, selector, limit):
    cursor = db.posts.find(selector, MESSAGE_FIELDS).sort([("createdAt", -1), ("_id", -1)]).limit(limit)
    return public_messages(db, cursor, "postId")


def post_key(db, post_id):
    candidates = [post_id]
    if ObjectId.is_valid(post_id):
        candidates.append(ObjectId(post_id))
    if post_id.isascii() and post_id.isdecimal() and len(post_id) <= 19 and int(post_id) <= 2**63 - 1:
        candidates.append(int(post_id))
    post = db.posts.find_one(
        {"$or": [{"_id": {"$in": candidates}}, {"postId": {"$in": candidates}}]},
        {"postId": 1},
    )
    if post is None:
        raise HTTPException(404, "Không tìm thấy bài viết")
    return post.get("postId", post["_id"])


def add_message(db, collection, data, id_field):
    author = profile(db, data["authorId"])
    message_id = str(ObjectId())
    row = {"_id": message_id, id_field: message_id, **data, "createdAt": datetime.now(UTC)}
    collection.insert_one(row)
    row.pop("_id")
    row["authorName"] = author["username"]
    return row


@app.post("/users/{user_id}", status_code=201)
def create_user(user_id: UserId, body: Profile, db: DB):
    user = {"userId": user_id, **body.model_dump()}
    db.users.insert_one(user.copy())
    return user


@app.get("/users/{user_id}")
def get_user(user_id: UserId, db: DB):
    return profile(db, user_id)


@app.patch("/users/{user_id}")
def update_user(user_id: UserId, body: Profile, db: DB):
    if not db.users.update_one({"userId": user_id}, {"$set": body.model_dump()}).matched_count:
        raise HTTPException(404, "Không tìm thấy người dùng")
    return {"userId": user_id, **body.model_dump()}


@app.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: UserId, db: DB):
    if not db.users.delete_one({"userId": user_id}).deleted_count:
        raise HTTPException(404, "Không tìm thấy người dùng")
    # Neo4j xoá node và cạnh qua dịch vụ đồng bộ; phía MongoDB xoá quan hệ ngay tại đây.
    db.friendships.delete_many({"$or": [{"low": user_id}, {"high": user_id}]})
    return Response(status_code=204)


@app.post("/posts", status_code=201)
def create_post(body: Message, db: DB):
    return add_message(db, db.posts, body.model_dump(), "postId")


@app.get("/users/{user_id}/posts")
def wall(user_id: UserId, db: DB, limit: Limit = 20):
    return posts_by(db, {"authorId": user_id}, limit)


@app.post("/posts/{post_id}/comments", status_code=201)
def create_comment(post_id: str, body: Message, db: DB):
    key = post_key(db, post_id)
    row = add_message(db, db.comments, {**body.model_dump(), "postId": key}, "commentId")
    return {**row, "postId": str(key)}


@app.get("/posts/{post_id}/comments")
def comments(post_id: str, db: DB, limit: Limit = 20):
    key = post_key(db, post_id)
    cursor = db.comments.find({"postId": key}, {**MESSAGE_FIELDS, "commentId": 1})
    rows = public_messages(db, cursor.sort([("createdAt", 1), ("_id", 1)]).limit(limit), "commentId")
    for row in rows:
        row["postId"] = str(key)
    return rows


@app.put("/users/{user_id}/friends/{other_id}")
def add_friend(user_id: UserId, other_id: UserId, db: DB, graph: Graph):
    if user_id == other_id:
        raise HTTPException(422, "Không thể kết bạn với chính mình")
    profile(db, user_id)
    profile(db, other_id)
    low, high = sorted((user_id, other_id))
    if any(not cypher(graph, queries.USER_EXISTS, user_id=uid) for uid in (low, high)):
        raise HTTPException(409, "Hồ sơ chưa đồng bộ sang Neo4j")
    # MongoDB (w:majority, 3 bản sao) là nguồn gốc của quan hệ; Neo4j là bản chiếu để truy vấn đồ thị.
    # Nếu Neo4j lỗi sau bước này, `python -m sync.resync_friends` dựng lại cạnh còn thiếu.
    db.friendships.update_one(
        {"_id": friendship_id(low, high)},
        {"$setOnInsert": {"low": low, "high": high, "since": datetime.now(UTC)}},
        upsert=True,
    )
    if not cypher(graph, queries.ADD_FRIEND, write=True, low=low, high=high):
        raise HTTPException(409, "Hồ sơ chưa đồng bộ sang Neo4j")
    return {"userId": user_id, "friendId": other_id}


@app.get("/users/{user_id}/friends")
def friends(user_id: UserId, graph: Graph, limit: Limit = 20):
    rows = cypher(graph, queries.FRIENDS, user_id=user_id, limit=limit)
    if not rows:
        raise HTTPException(404, "Không tìm thấy người dùng trong Neo4j")
    return rows[0]["friends"]


@app.get("/users/{user_id}/suggestions")
def suggestions(user_id: UserId, db: DB, graph: Graph, limit: Limit = 20):
    profile(db, user_id)
    rows = cypher(graph, queries.SUGGESTIONS, user_id=user_id, limit=limit)
    if not rows:
        if not cypher(graph, queries.USER_EXISTS, user_id=user_id):
            raise HTTPException(409, "Hồ sơ chưa đồng bộ sang Neo4j")
        return []
    ids = [row["userId"] for row in rows]
    profiles = {u["userId"]: u for u in db.users.find({"userId": {"$in": ids}}, USER_FIELDS)}
    return [{**row, **profiles[row["userId"]]} for row in rows if row["userId"] in profiles]


@app.get("/users/{user_id}/path/{other_id}")
def shortest_path(user_id: UserId, other_id: UserId, graph: Graph):
    if user_id == other_id:
        if cypher(graph, queries.USER_EXISTS, user_id=user_id):
            return {"path": [user_id], "distance": 0}
    else:
        rows = cypher(graph, queries.SHORTEST_PATH, user_id=user_id, other_id=other_id)
        if rows:
            return rows[0]
    raise HTTPException(404, "Không có đường đi giữa hai người dùng")


@app.get("/graph/most-friends")
def most_friends(graph: Graph, limit: Limit = 20):
    return cypher(graph, queries.MOST_FRIENDS, limit=limit)


@app.get("/users/{user_id}/feed")
def feed(user_id: UserId, db: DB, graph: Graph, limit: Limit = 20):
    profile(db, user_id)
    rows = cypher(graph, queries.FRIENDS, user_id=user_id, limit=500)
    if not rows:
        raise HTTPException(409, "Hồ sơ chưa đồng bộ sang Neo4j")
    friend_ids = rows[0]["friends"]
    return posts_by(db, {"authorId": {"$in": friend_ids}}, limit) if friend_ids else []
