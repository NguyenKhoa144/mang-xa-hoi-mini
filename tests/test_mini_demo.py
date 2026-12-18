"""Kiểm tra HTTP và ghép kết quả bằng dữ liệu giả lập. Không kết nối hai CSDL."""
import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from neo4j.exceptions import ServiceUnavailable
from pymongo.errors import ServerSelectionTimeoutError
from app import read_api as api
from app.main import app
from seed.generator import posts, SIZES


class Endpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.db = app.state.db = MagicMock()
        app.state.graph = MagicMock()
        self.db.users.find_one.return_value = {"userId": 1}
        self.graph = self.enterContext(patch.object(api, "graph_rows"))

    def test_feed(self):
        self.graph.return_value = [{"ids":[2, 3]}]
        cursor = self.db.posts.find.return_value
        cursor.sort.return_value.limit.return_value.max_time_ms.return_value = [
            p for p in reversed(list(posts(SIZES["tiny"], 42))) if p["authorId"] in [2,3]]
        response = self.client.get("/feed/1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p["postId"] for p in response.json()["items"]], [8,7,6,5])
        self.assertEqual(self.db.posts.find.call_args.args[0]["authorId"], {"$in":[2,3]})
        cursor.sort.assert_called_once_with([("createdAt",-1),("postId",-1)])
        cursor.sort.return_value.limit.assert_called_once_with(20)

    def test_suggestions_keep_ranking(self):
        self.graph.side_effect = [[{"id":1}], [{"userId":4,"mutual":1},{"userId":5,"mutual":1}]]
        self.db.users.find.return_value.max_time_ms.return_value = [
            {"userId":5,"username":"nam"}, {"userId":4,"username":"tu"}]
        self.assertEqual(self.client.get("/suggestions/1").json()["items"],
                         [{"userId":4,"mutual":1,"username":"tu"},{"userId":5,"mutual":1,"username":"nam"}])

    def test_no_friends(self):
        self.graph.side_effect = [[{"ids":[]}],[{"id":1}]]
        self.assertEqual(self.client.get("/feed/1").json(), {"items":[]})
        self.db.posts.find.assert_not_called()

    def test_missing_sync(self):
        self.graph.side_effect = [[{"ids":[]}],[]]
        self.assertEqual(self.client.get("/feed/1").status_code, 409)

    def test_missing_user(self):
        self.db.users.find_one.return_value = None
        self.assertEqual(self.client.get("/feed/555").status_code, 404)
        self.graph.assert_not_called()

    def test_database_unavailable(self):
        self.graph.side_effect = ServiceUnavailable("test")
        self.assertEqual(self.client.get("/feed/1").status_code, 503)
        self.db.users.find_one.side_effect = ServerSelectionTimeoutError("test")
        self.assertEqual(self.client.get("/suggestions/1").status_code, 503)

    def test_limit(self):
        self.assertEqual(self.client.get("/feed/1?limit=0").status_code, 422)
