"""Neo4j nhân bản trên nhiều máy (MongoDB phân mảnh, Neo4j nhân bản).

Neo4j Community không có cụm, nên nhóm tự nhân bản ở tầng ứng dụng:
- Mỗi máy chạy một Neo4j độc lập; MongoDB (users + friendships) là nguồn gốc.
- Ghi: chạy trên mọi bản đang sống; bản nào lỗi bị đánh dấu "chưa khớp".
- Đọc: lấy bản đã khớp đầu tiên theo thứ tự node1 → node2 → node3; bản lỗi bị bỏ qua
  trong một khoảng ngắn, nên node1 sập thì đọc chuyển sang node2/node3.
- Bản "chưa khớp" được dựng lại từ MongoDB (sync/replicas.py) trước khi nhận đọc lại.
"""
import logging
import threading
import time

from neo4j import GraphDatabase, Query
from neo4j.exceptions import DriverError, Neo4jError

LOG = logging.getLogger(__name__)
DOWN_SECONDS = 10


def replica_error(exc):
    """Lỗi do bản Neo4j (mất kết nối, đang khởi động), không phải lỗi câu truy vấn."""
    if isinstance(exc, DriverError):
        return True
    return isinstance(exc, Neo4jError) and exc.is_retryable()


class Replica:
    def __init__(self, name, uri, driver):
        self.name, self.uri, self.driver = name, uri, driver
        self.fresh = False          # đã đối chiếu với MongoDB
        self.down_until = 0.0       # thời điểm được thử lại sau lỗi kết nối
        self.last_error = None
        self.lock = threading.Lock()

    @property
    def down(self):
        return time.monotonic() < self.down_until

    def run(self, text, params, *, write=False, timeout=3):
        mode = "WRITE" if write else "READ"
        with self.driver.session(default_access_mode=mode) as session:
            result = session.run(Query(text, timeout=timeout), params)
            rows = result.data()
            result.consume()
            return rows

    def ping(self):
        try:
            self.driver.verify_connectivity()
            return True
        except Exception as exc:  # noqa: BLE001 - mọi lỗi đều là "chưa tới được"
            self.last_error = str(exc)[:200]
            return False

    def failed(self, exc):
        self.fresh = False
        self.down_until = time.monotonic() + DOWN_SECONDS
        self.last_error = str(exc)[:200]
        LOG.warning("Neo4j %s lỗi, tạm bỏ qua và sẽ dựng lại từ MongoDB: %s", self.name, self.last_error)

    def status(self):
        return {"name": self.name, "uri": self.uri, "fresh": self.fresh,
                "down": self.down, "lastError": self.last_error}


class GraphReplicas:
    def __init__(self, replicas):
        if not replicas:
            raise ValueError("Cần ít nhất một Neo4j")
        self.replicas = list(replicas)

    @classmethod
    def from_uris(cls, uris, auth, **driver_kw):
        reps = []
        for i, uri in enumerate(uris, 1):
            reps.append(Replica(f"neo4j-{i}", uri, GraphDatabase.driver(uri, auth=auth, **driver_kw)))
        return cls(reps)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        for r in self.replicas:
            r.driver.close()

    def read_order(self):
        alive = [r for r in self.replicas if not r.down]
        fresh = [r for r in alive if r.fresh]
        # Chưa bản nào khớp (vừa khởi động): đọc theo thứ tự node1 → node3.
        return fresh or alive or list(self.replicas)

    def read(self, text, params=None, *, timeout=3):
        error = None
        for r in self.read_order():
            try:
                return r.run(text, params or {}, timeout=timeout)
            except (DriverError, Neo4jError) as exc:
                if not replica_error(exc):
                    raise
                r.failed(exc)
                error = exc
        raise error

    def write(self, text, params=None, *, timeout=3):
        targets = [r for r in self.replicas if not r.down] or list(self.replicas)
        results, error = {}, None
        for r in targets:
            try:
                results[r.name] = r.run(text, params or {}, write=True, timeout=timeout)
            except (DriverError, Neo4jError) as exc:
                if not replica_error(exc):
                    raise
                r.failed(exc)
                error = exc
        if not results:
            raise error
        # Trả kết quả của bản mà lệnh đọc sẽ dùng, để ghi rồi đọc lại thấy cùng một bản.
        for r in self.read_order():
            if r.name in results:
                return results[r.name]
        return next(iter(results.values()))

    def session(self, **kw):
        """Tương thích code cũ dùng graph.session(): mở phiên trên bản đọc ưu tiên."""
        return self.read_order()[0].driver.session(**kw)

    def status(self):
        return [r.status() for r in self.replicas]
