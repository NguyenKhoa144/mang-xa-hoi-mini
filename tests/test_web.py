"""Kiểm tra trang giao diện và truy vấn bình luận mà không khởi động CSDL."""
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.minisocial import app


class Web(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_assets_and_api_docs(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Nhịp Cầu", home.text)
        for url in ["/ui/main.js", "/ui/main.css", "/ui/river.svg", "/docs"]:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/ui/.env").status_code, 404)
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/feed/{uid}", paths)
        self.assertIn("/suggestions/{uid}", paths)
        self.assertIn("/posts/{post_id}/comments", paths)

    def test_comments_filter_and_limit(self):
        db = MagicMock()
        cursor = db.comments.find.return_value
        expected = [{"commentId": 7, "authorId": 3, "content": "Bình luận 7"}]
        cursor.sort.return_value.limit.return_value.max_time_ms.return_value = expected
        with patch.object(app.state, "db", db, create=True):
            response = self.client.get("/posts/12/comments?limit=4")
        self.assertEqual(response.json(), {"items": expected})
        self.assertEqual(db.comments.find.call_args.args[0], {"postId": 12})
        cursor.sort.assert_called_once_with([("createdAt", 1), ("commentId", 1)])
        cursor.sort.return_value.limit.assert_called_once_with(4)

    def test_invalid_parameters(self):
        for path in ["/posts/0/comments", "/posts/2/comments?limit=101"]:
            self.assertEqual(self.client.get(path).status_code, 422)
