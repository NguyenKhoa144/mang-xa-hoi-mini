import os
from contextlib import contextmanager

from neo4j import GraphDatabase, Query
from pymongo import MongoClient
from pymongo.write_concern import WriteConcern

from app.graph_replicas import GraphReplicas
from seed.load_neo4j import ROOT, load_env

DRIVER_OPTIONS = dict(connection_timeout=3, connection_acquisition_timeout=3, max_transaction_retry_time=0,
                      notifications_min_severity="OFF")


def neo4j_uris():
    """NEO4J_URIS (cách nhau bằng dấu phẩy) bật chế độ nhân bản; không có thì dùng NEO4J_URI."""
    uris = [u.strip() for u in os.getenv("NEO4J_URIS", "").split(",") if u.strip()]
    return uris or [os.getenv("NEO4J_URI", "bolt://localhost:7687")]


def open_graph():
    auth = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "doi_mat_khau_nay"))
    uris = neo4j_uris()
    if len(uris) > 1:
        return GraphReplicas.from_uris(uris, auth, **DRIVER_OPTIONS)
    return GraphDatabase.driver(uris[0], auth=auth, **DRIVER_OPTIONS)


@contextmanager
def connect():
    load_env(ROOT / ".env")
    with MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017"), timeoutMS=3000, tz_aware=True
    ) as mongo, open_graph() as graph:
        db = mongo.get_database(os.getenv("MONGO_DB", "socialdb"), write_concern=WriteConcern("majority"))
        yield db, graph


def cypher(graph, text, *, write=False, timeout=3, **params):
    if isinstance(graph, GraphReplicas):
        return (graph.write if write else graph.read)(text, params, timeout=timeout)
    with graph.session(default_access_mode="WRITE" if write else "READ") as session:
        result = session.run(Query(text, timeout=timeout), params)
        rows = result.data()
        result.consume()
        return rows
