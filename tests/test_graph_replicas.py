"""Neo4j nhân bản: đọc chuyển sang bản còn sống, ghi vào mọi bản, bản lỗi bị đánh dấu chưa khớp."""
import pytest
from neo4j.exceptions import CypherSyntaxError, ServiceUnavailable

from app.graph_replicas import GraphReplicas, Replica
from app.storage import cypher


class FakeReplica(Replica):
    def __init__(self, name, rows=None, broken=False):
        super().__init__(name, f"bolt://{name}:7687", driver=None)
        self.rows, self.broken, self.writes, self.fresh = rows or [], broken, [], True

    def run(self, text, params, *, write=False, timeout=3):
        if self.broken:
            raise ServiceUnavailable(f"{self.name} tắt")
        if text == "SAI":
            raise CypherSyntaxError("sai cú pháp")
        if write:
            self.writes.append(text)
        return [{"from": self.name}]


def cluster(*broken):
    return GraphReplicas([FakeReplica(f"n{i}", broken=i in broken) for i in (1, 2, 3)])


def test_doc_tu_node1_khi_ca_ba_song():
    assert cypher(cluster(), "MATCH (n) RETURN n") == [{"from": "n1"}]


def test_node1_sap_thi_doc_chuyen_sang_node2():
    g = cluster(1)
    assert cypher(g, "MATCH (n) RETURN n") == [{"from": "n2"}]
    n1 = g.replicas[0]
    assert not n1.fresh and n1.down
    # Lần sau không thử lại node1 trong thời gian tạm bỏ qua.
    n1.broken = False
    assert cypher(g, "MATCH (n) RETURN n") == [{"from": "n2"}]


def test_ghi_vao_moi_ban_con_song():
    g = cluster(2)
    assert cypher(g, "CREATE (n)", write=True) == [{"from": "n1"}]
    assert [len(r.writes) for r in g.replicas] == [1, 0, 1]
    assert not g.replicas[1].fresh


def test_ca_ba_sap_thi_bao_loi_ket_noi():
    with pytest.raises(ServiceUnavailable):
        cypher(cluster(1, 2, 3), "MATCH (n) RETURN n")
    with pytest.raises(ServiceUnavailable):
        cypher(cluster(1, 2, 3), "CREATE (n)", write=True)


def test_loi_cau_lenh_khong_danh_dau_ban_hong():
    g = cluster()
    with pytest.raises(CypherSyntaxError):
        cypher(g, "SAI")
    assert all(r.fresh and not r.down for r in g.replicas)


def test_ban_chua_khop_khong_nhan_doc_neu_con_ban_khop():
    g = cluster()
    g.replicas[0].fresh = False
    assert cypher(g, "MATCH (n) RETURN n") == [{"from": "n2"}]
