import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.cypher import queries
from app.main import DELETED_USER, app
from app.storage import connect, cypher
from seed.load_neo4j import CYPHER_CONSTRAINT, ROOT
from sync.check_consistency import differences
from sync.resync_friends import friend_differences, resync
from sync.sync_service import CHECKPOINT, rebuild

FIRST, SECOND, THIRD, FOURTH, FIFTH, SIXTH = range(900001, 900007)
SAMPLE = ROOT / "scripts/neo4j/sample_graph.cypher"


@pytest.fixture
def stores():
    if os.environ.get("MXH_TV2_TEST") != "1":
        pytest.skip("Đặt MXH_TV2_TEST=1 trên cụm thử nghiệm riêng, dữ liệu trống")
    with connect() as (db, graph):
        if any(db[name].find_one() for name in ("users", "posts", "comments", "friendships", "sync_checkpoints")):
            pytest.fail("MongoDB phải trống để chạy kiểm thử TV2")
        if cypher(graph, queries.GRAPH_USER_IDS):
            pytest.fail("Neo4j phải trống để chạy kiểm thử TV2")
        try:
            yield db, graph
        finally:
            ids = list(range(FIRST, SIXTH + 1))
            db.comments.delete_many({"authorId": {"$in": ids}})
            db.posts.delete_many({"authorId": {"$in": ids}})
            db.users.delete_many({"userId": {"$in": ids}})
            db.friendships.delete_many({"$or": [{"low": {"$in": ids}}, {"high": {"$in": ids}}]})
            db.sync_checkpoints.delete_one({"_id": CHECKPOINT})
            cypher(graph, queries.PRUNE_USERS, write=True, ids=ids)


@contextmanager
def worker(tmp_path: Path):
    log = tmp_path / "worker.log"
    with log.open("ab") as output:
        proc = subprocess.Popen(
            [sys.executable, "-m", "sync.sync_service"], cwd=ROOT, stdout=output, stderr=output,
        )
        try:
            yield proc, log
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def eventually(process, predicate):
    proc, log = process
    until = monotonic() + 20
    while monotonic() < until and proc.poll() is None:
        if predicate():
            return
        sleep(0.1)
    pytest.fail(log.read_text(encoding="utf-8", errors="replace"))


def test_http_validation():
    with TestClient(app) as http:
        assert http.get("/docs").status_code == 200
        assert http.post("/posts", json={"content": "missing author"}).status_code == 422
        assert http.post("/users/0", json={"username": "invalid id"}).status_code == 422
        assert http.post("/users/3", json={"username": "  "}).status_code == 422


def test_t7_targeted_and_scatter_gather(stores):
    db, _ = stores
    targeted = db.posts.find({"authorId": FIRST}).explain()
    scatter = db.posts.find({"content": "sample"}).explain()
    assert targeted["queryPlanner"]["winningPlan"]["stage"] == "SINGLE_SHARD"
    assert scatter["queryPlanner"]["winningPlan"]["stage"] == "SHARD_MERGE"


def test_t8_api_on_sample_graph(stores):
    db, graph = stores
    cypher(graph, CYPHER_CONSTRAINT, write=True)
    sample = SAMPLE.read_text(encoding="utf-8")
    for query in sample.split(";")[:2]:
        cypher(graph, query, write=True)
    db.users.insert_many(cypher(graph, queries.GRAPH_USERS))

    now = datetime.now(UTC)
    db.posts.insert_many([
        {"postId": 1, "authorId": SECOND, "content": "first", "createdAt": now},
        {"authorId": THIRD, "content": "latest", "createdAt": now + timedelta(seconds=1)},
        {"authorId": FOURTH, "content": "outside feed", "createdAt": now},
    ])
    with TestClient(app) as http:
        assert http.get(f"/users/{FIRST}/friends").json() == [SECOND, THIRD]
        assert http.get(f"/users/{FIRST}/path/{SIXTH}").json() == {
            "path": [FIRST, SECOND, FOURTH, SIXTH], "distance": 3,
        }
        assert http.get("/graph/most-friends?limit=2").json() == [
            {"userId": SECOND, "friendCount": 3}, {"userId": THIRD, "friendCount": 3},
        ]
        feed = http.get(f"/users/{FIRST}/feed").json()
        assert [post["content"] for post in feed] == ["latest", "first"]
        suggestions = http.get(f"/users/{FIRST}/suggestions").json()
        assert [(row["userId"], row["mutualFriends"]) for row in suggestions] == [(FOURTH, 1), (FIFTH, 1)]

        for a, b in [(FIRST, FOURTH), (FOURTH, FIRST)]:
            assert http.put(f"/users/{a}/friends/{b}").status_code == 200
        assert http.get(f"/users/{FIRST}/friends").json() == [SECOND, THIRD, FOURTH]

        post = http.post("/posts", json={"authorId": FIRST, "content": "new"}).json()
        for post_id in [post["postId"], "1", feed[0]["postId"]]:
            url = f"/posts/{post_id}/comments"
            response = http.post(url, json={"authorId": THIRD, "content": "comment"})
            assert response.status_code == 201
            assert response.json()["postId"] == post_id
            assert http.get(url).json()[0]["content"] == "comment"
        assert http.delete(f"/users/{THIRD}").status_code == 204
        assert http.get(f"/users/{THIRD}/posts").json()[0]["authorName"] == DELETED_USER
        assert http.get("/posts/1/comments").json()[0]["authorName"] == DELETED_USER


def test_t9_restart_after_user_changes(stores, tmp_path):
    db, graph = stores
    db.users.insert_one({"userId": FIRST, "username": "before"})
    rebuild(db, graph)

    with TestClient(app) as http:
        assert http.post(f"/users/{SECOND}", json={"username": "second"}).status_code == 201
        assert http.post(f"/users/{SIXTH}", json={"username": "second"}).status_code == 409
        assert http.put(f"/users/{FIRST}/friends/{SECOND}").status_code == 409
        assert http.get(f"/users/{SECOND}/suggestions").status_code == 409
        assert http.get(f"/users/{SECOND}/feed").status_code == 409

        with worker(tmp_path) as running:
            eventually(running, lambda: "token" in db.sync_checkpoints.find_one({"_id": CHECKPOINT}))
            assert http.put(f"/users/{FIRST}/friends/{SECOND}").status_code == 200

        assert http.patch(f"/users/{FIRST}", json={"username": "after"}).status_code == 200
        assert http.delete(f"/users/{SECOND}").status_code == 204
        assert http.post(f"/users/{THIRD}", json={"username": "third"}).status_code == 201

        with worker(tmp_path) as running:
            eventually(running, lambda: not any(differences(db, graph).values()))
            assert http.get(f"/users/{FIRST}/friends").json() == []
            assert http.put(f"/users/{FIRST}/friends/{THIRD}").status_code == 200

        rebuild(db, graph)
        assert http.get(f"/users/{FIRST}/friends").json() == [THIRD]
        assert not any(differences(db, graph).values())


def test_t10_friendships_survive_graph_loss(stores):
    db, graph = stores
    db.users.insert_many([{"userId": uid, "username": f"u{uid}"} for uid in (FIRST, SECOND, THIRD)])
    rebuild(db, graph)
    with TestClient(app) as http:
        assert http.put(f"/users/{SECOND}/friends/{FIRST}").status_code == 200
        assert http.put(f"/users/{FIRST}/friends/{THIRD}").status_code == 200
    assert db.friendships.count_documents({}) == 2
    assert db.friendships.find_one({"_id": f"{FIRST}-{SECOND}"})["low"] == FIRST

    # Mất toàn bộ dữ liệu Neo4j: dựng lại User từ MongoDB rồi FRIEND từ friendships.
    cypher(graph, "MATCH (n:User) DETACH DELETE n", write=True)
    rebuild(db, graph)
    assert friend_differences(db, graph)["missingInNeo4j"] == [[FIRST, SECOND], [FIRST, THIRD]]
    assert resync(db, graph) == {"merged": 2, "pruned": 0}
    assert not any(friend_differences(db, graph).values())
    with TestClient(app) as http:
        assert http.get(f"/users/{FIRST}/friends").json() == [SECOND, THIRD]
        assert http.delete(f"/users/{THIRD}").status_code == 204
    assert db.friendships.count_documents({}) == 1
