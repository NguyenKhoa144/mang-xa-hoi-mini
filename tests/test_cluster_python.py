import tempfile
import unittest
from pathlib import Path

from scripts.cluster.python_env import connection, read_settings


class ClusterSettings(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(MONGO_APP_USER="u", MONGO_APP_PASSWORD="p@ss", NEO4J_PASSWORD="demo")
        for i in range(1, 4):
            self.cfg[f"NODE{i}_ADDR"] = "host-gateway"
            self.cfg[f"NODE{i}_MONGOS_PORT"] = str(26917 + 100*i)

    def test_local(self):
        result = connection(self.cfg)
        self.assertIn("u:p%40ss@127.0.0.1:27017,127.0.0.1:27117,127.0.0.1:27217/", result["MONGO_URI"])
        self.assertEqual(result["NEO4J_URI"], "bolt://127.0.0.1:7687")

    def test_lan(self):
        for i in range(1, 4):
            self.cfg[f"NODE{i}_ADDR"] = f"node{i}"
            self.cfg[f"NODE{i}_MONGOS_PORT"] = "27017"
        result = connection(self.cfg)
        self.assertIn("node1:27017,node2:27017,node3:27017/", result["MONGO_URI"])
        self.assertEqual(result["NEO4J_URI"], "bolt://node1:7687")
        self.assertNotIn("MONGO_ADMIN_PASSWORD", result)

    def test_duplicate_setting(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "cluster.env"
            p.write_text("NODE1_ADDR=node1\nNODE1_ADDR=node2\n")
            with self.assertRaises(ValueError):
                read_settings(p)
