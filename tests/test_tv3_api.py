"""T8 contract test: set TV3_API_SPEC to the team's read-only tiny-fixture JSON."""
import json
import os
from pathlib import Path
import unittest
from urllib.request import urlopen
from seed.generator import posts, SIZES


def select(value, path):
    for key in path:
        value = value[key]
    return value


def fetch_ids(spec, name):
    endpoint = spec[name]
    with urlopen(spec["base_url"].rstrip("/") + "/" + endpoint["path"].lstrip("/"), timeout=8) as r:
        data = json.load(r)
    rows = select(data, endpoint["items_path"])
    if not isinstance(rows, list):
        raise ValueError("items_path phải trỏ đến danh sách")
    return [select(item, endpoint["id_path"]) for item in rows]


@unittest.skipUnless(os.getenv("TV3_API_SPEC"), "Đang chờ hợp đồng API/cụm tiny")
class TinyAPI(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(Path(os.environ["TV3_API_SPEC"]).read_text())

    def test_feed(self):
        dataset = posts(SIZES["tiny"], self.spec.get("seed", 42))
        expected = [p["postId"] for p in sorted(dataset,key=lambda d:d["createdAt"],reverse=True)
                    if p["authorId"] in (2,3)]
        self.assertEqual(fetch_ids(self.spec, "feed"), expected)

    def test_suggestions(self):
        ids = fetch_ids(self.spec, "suggestions")
        self.assertCountEqual(ids, [4,5])
