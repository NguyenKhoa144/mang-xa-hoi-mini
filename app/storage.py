import os
from contextlib import contextmanager

from neo4j import GraphDatabase, Query
from pymongo import MongoClient
from pymongo.write_concern import WriteConcern

from seed.load_neo4j import ROOT, load_env


@contextmanager
def connect():
    load_env(ROOT / ".env")
    with MongoClient(
        os.getenv("MONGO_URI", "mongodb://localhost:27017"), timeoutMS=3000, tz_aware=True
    ) as mongo, GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "doi_mat_khau_nay")),
        connection_timeout=3,
        connection_acquisition_timeout=3,
        max_transaction_retry_time=0,
    ) as graph:
        db = mongo.get_database(os.getenv("MONGO_DB", "socialdb"), write_concern=WriteConcern("majority"))
        yield db, graph


def cypher(graph, text, *, write=False, timeout=3, **params):
    with graph.session(default_access_mode="WRITE" if write else "READ") as session:
        result = session.run(Query(text, timeout=timeout), params)
        rows = result.data()
        result.consume()
        return rows
