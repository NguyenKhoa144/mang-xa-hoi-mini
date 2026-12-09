import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark.measure import measure, summary
from seed.generator import SIZES, users, posts, comments, friendships, write_friends
from seed.run import batches


class Offline(unittest.TestCase):
    def test_shapes_and_foreign_keys(self):
        s = SIZES["S"]
        us = list(users(s))
        ids = {u["userId"] for u in us}
        self.assertEqual(len(ids), s.users)
        self.assertEqual(len({u["username"] for u in us}), s.users)
        ps = {p["_id"]: p for p in posts(s, 42)}
        self.assertEqual(len(ps), s.posts)
        self.assertTrue(all(p["authorId"] in ids for p in ps.values()))
        seen = set()
        for c in comments(s, 42):
            self.assertIn(c["authorId"], ids)
            self.assertGreater(c["createdAt"], ps[c["postId"]]["createdAt"])
            seen.add(c["_id"])
        self.assertEqual(len(seen), s.comments)

    def test_all_graphs(self):
        for s in SIZES.values():
            edges = friendships(s, 42)
            self.assertEqual(len(set(edges)), s.friends)
            self.assertTrue(all(1 <= a < b <= s.users for a,b in edges))
            self.assertEqual(edges, friendships(s, 42))

    def test_seed_and_tiny_answers(self):
        s = SIZES["tiny"]
        self.assertEqual(list(posts(s, 0)), list(posts(s, 0)))
        self.assertNotEqual(list(posts(s, 0)), list(posts(s, 1)))
        edges = friendships(s, 42)
        self.assertEqual({b for a,b in edges if a == 1}, {2,3})
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"friends.csv"
            write_friends(out, edges)
            with out.open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), 6)

    def test_batches_and_percentile(self):
        self.assertEqual(list(batches(range(5),2)),[[0,1],[2,3],[4]])
        self.assertEqual(summary(list(range(1,31))), (15.5,29))

    def test_growth_preserves_smaller_data(self):
        from itertools import islice
        for small, big in (("tiny","S"),("S","M")):
            a,b = SIZES[small], SIZES[big]
            for make, n in ((posts,a.posts),(comments,a.comments)):
                self.assertEqual(list(make(a,42)),list(islice(make(b,42),n)))
            self.assertTrue(set(friendships(a,42)) <= set(friendships(b,42)))

    def test_measure_records_errors(self):
        buf = io.StringIO()
        def broken():
            raise ValueError("fixture")
        with self.assertRaises(ValueError):
            measure(broken, csv.writer(buf))
        self.assertIn("ValueError", buf.getvalue())

    def test_measure_warmups(self):
        buf = io.StringIO()
        measure(lambda: None, csv.writer(buf))
        self.assertEqual(buf.getvalue().count("measured"), 30)
        self.assertEqual(buf.getvalue().count("warmup"), 5)
