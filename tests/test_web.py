"""Kiểm thử ứng dụng chung, không ghi vào cụm của nhóm."""
import os
import unittest
from contextlib import nullcontext
from threading import Event
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app import main
from app.minisocial import app
from sync import sync_service


class Web(unittest.TestCase):
    def setUp(self):
        self.db, self.graph = MagicMock(), MagicMock()
        self.enterContext(patch.dict(os.environ, {"MXH_SYNC": "0"}))
        self.enterContext(patch.object(main, "connect", return_value=nullcontext((self.db, self.graph))))
        self.client = self.enterContext(TestClient(app))

    def test_assets_and_api_docs(self):
        self.assertIs(app, main.app)
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Nhịp Cầu", home.text)
        for url in ["/ui/main.js", "/ui/main.css", "/ui/river.svg", "/docs"]:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/ui/.env").status_code, 404)
        paths = self.client.get("/openapi.json").json()["paths"]
        for url in ["/feed/{uid}", "/suggestions/{uid}", "/users/{user_id}/feed",
                    "/users/{user_id}/suggestions", "/graph/most-friends", "/sync/status"]:
            self.assertIn("get", paths[url])
        self.assertEqual(set(paths["/posts/{post_id}/comments"]), {"get", "post"})
        self.assertEqual(set(paths["/users/{user_id}"]), {"get", "post", "patch", "delete"})
        self.assertEqual(self.client.get("/sync/status").json(), {"status": "disabled"})

    def test_comments_filter_and_limit(self):
        self.db.posts.find_one.return_value = {"_id": 12, "postId": 12}
        self.db.users.find.return_value = [{"userId": 3, "username": "An"}]
        cursor = self.db.comments.find.return_value
        row = {"_id": 7, "postId": 12, "commentId": 7, "authorId": 3, "content": "Bình luận 7"}
        cursor.sort.return_value.limit.side_effect = lambda n: [row.copy()]
        response = self.client.get("/posts/12/comments?limit=4")
        expected = [{"postId": "12", "commentId": "7", "authorId": 3, "authorName": "An",
                     "content": "Bình luận 7"}]
        self.assertEqual(response.json(), expected)
        self.assertEqual(self.db.comments.find.call_args.args[0], {"postId": 12})
        cursor.sort.assert_called_once_with([("createdAt", 1), ("_id", 1)])
        cursor.sort.return_value.limit.assert_called_once_with(4)
        self.assertEqual(self.client.get("/posts/12/comments?format=items").json(), {"items": expected})

    def test_post_then_comment(self):
        self.db.users.find_one.return_value = {"userId": 2, "username": "Đăng"}
        body = {"authorId": 2, "content": "Xin chào"}
        response = self.client.post("/posts", json=body)
        self.assertEqual(response.status_code, 201)
        key = response.json()["postId"]
        self.assertIsInstance(key, str)
        self.assertEqual(len(key), 24)
        self.db.posts.find_one.return_value = {"_id": key, "postId": key}
        response = self.client.post(f"/posts/{key}/comments", json=body)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["authorName"], "Đăng")
        self.assertEqual(self.db.comments.insert_one.call_args.args[0]["postId"], key)

    def test_invalid_parameters(self):
        for path in ["/posts/0/comments", "/posts/2/comments?limit=101",
                     "/users/2/feed?limit=0", "/users/1/suggestions?limit=500"]:
            self.assertEqual(self.client.get(path).status_code, 422)
        self.db.posts.find_one.return_value = None
        self.assertEqual(self.client.get("/posts/100/comments").status_code, 404)

    def test_tv2_and_tv3_same_connections(self):
        self.db.users.find_one.return_value = {"userId": 1, "username": "Lan"}
        self.db.users.find.return_value = [{"userId": 2, "username": "Tuấn"}]
        with patch.object(main, "cypher", return_value=[{"userId": 2, "mutualFriends": 3}]) as tv2:
            rows = self.client.get("/users/1/suggestions").json()
            self.assertIs(tv2.call_args.args[0], self.graph)
            self.assertEqual(rows[0]["mutualFriends"], 3)
        with patch("app.read_api.graph_rows", side_effect=[[{"id": 1}], [{"userId": 2, "mutual": 3}]]) as tv3:
            self.db.users.find.return_value = MagicMock()
            self.db.users.find.return_value.max_time_ms.return_value = [{"userId": 2, "username": "Tuấn"}]
            response = self.client.get("/suggestions/1")
            self.assertIs(tv3.call_args.args[0], self.graph)
            self.assertEqual(response.json()["items"][0]["username"], rows[0]["username"])


class SyncLifecycle(unittest.TestCase):
    def test_stop_before_closing_clients(self):
        started, stopped = Event(), Event()
        db, graph = MagicMock(), MagicMock()

        def watch(mongo, neo, *, stop, on_status, prune):
            self.assertIs(mongo, db)
            self.assertIs(neo, graph)
            self.assertFalse(prune)
            on_status("watching")
            started.set()
            if stop.wait(5):
                stopped.set()

        with patch.dict(os.environ, {"MXH_SYNC": "1"}), \
                patch.object(main, "connect", return_value=nullcontext((db, graph))), \
                patch.object(main, "run_sync", side_effect=watch) as run:
            with TestClient(app) as http:
                self.assertTrue(started.wait(2))
                self.assertEqual(http.get("/sync/status").json(), {"status": "watching"})
                self.assertEqual(http.get("/").status_code, 200)
            self.assertTrue(stopped.is_set())
            run.assert_called_once()

    def test_rebuild_timeout_does_not_change_api_queries(self):
        db, graph = MagicMock(), MagicMock()
        db.command.return_value = {"operationTime": 123}
        db.users.with_options.return_value.find.return_value = [
            {"_id": 1, "userId": 1, "username": "An"}
        ]
        run = graph.session.return_value.__enter__.return_value.run
        run.return_value.data.return_value = []
        sync_service.rebuild(db, graph, prune=False)
        self.assertEqual([call.args[0].timeout for call in run.call_args_list], [60] * 4)
        self.assertEqual(run.call_args_list[0].args[0].text, sync_service.CYPHER_CONSTRAINT)
        self.assertEqual(run.call_args_list[2].args[1]["rows"][0]["userId"], 1)
        main.cypher(graph, main.queries.USER_EXISTS, user_id=1)
        self.assertEqual(run.call_args.args[0].timeout, 3)
        self.assertEqual(run.call_args.args[1], {"user_id": 1})

    def test_no_automatic_prune(self):
        db, graph = MagicMock(), MagicMock()
        db.command.return_value = {"operationTime": 123}
        db.users.with_options.return_value.find.return_value = []
        with patch.object(sync_service, "cypher", return_value=[{"userId": 4}]) as query:
            with self.assertRaisesRegex(RuntimeError, "Neo4j"):
                sync_service.rebuild(db, graph, prune=False)
            self.assertFalse(any(c.args[1] == main.queries.PRUNE_USERS for c in query.call_args_list))
        db.sync_checkpoints.replace_one.assert_not_called()
