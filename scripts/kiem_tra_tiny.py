"""Kiểm thử hai API bằng hai CSDL tạm, không dùng volume hoặc URI của nhóm."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError
from pymongo import MongoClient
from pymongo.errors import PyMongoError
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, cwd=ROOT).strip()


@contextmanager
def temporary_db(image, port, *args):
    cid = docker("run", "--rm", "-d", "-p", f"127.0.0.1::{port}", *args, image)
    try:
        addr = docker("port", cid, f"{port}/tcp")
        host, _, value = addr.partition(":")
        if host != "127.0.0.1" or not value.isdigit():
            raise RuntimeError("Không xác định được cổng nội bộ của container thử.")
        yield addr
    finally:
        docker("stop", cid)


def wait_for_databases(mongo, bolt, password):
    end = time.monotonic() + 150
    while True:
        try:
            with MongoClient(mongo, serverSelectionTimeoutMS=1500) as client:
                client.admin.command("ping")
            with GraphDatabase.driver(bolt, auth=("neo4j", password),
                                      connection_timeout=2, connection_acquisition_timeout=3) as graph:
                graph.verify_connectivity()
            return
        except (PyMongoError, DriverError, Neo4jError, OSError) as error:
            if time.monotonic() >= end:
                raise RuntimeError("CSDL tạm chưa sẵn sàng sau 150 giây. Kiểm tra Docker và RAM.") from error
            time.sleep(2)


def run(*args, **variables):
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT,
                   env={**os.environ, **variables})


def check_http():
    from app.minisocial import app

    with socket.socket() as sock, tempfile.TemporaryDirectory() as folder:
        sock.bind(("127.0.0.1", 0))
        address = "http://127.0.0.1:" + str(sock.getsockname()[1])
        spec = json.loads((ROOT / "tests/tv3_tiny.json").read_text())
        spec["base_url"] = address
        path = Path(folder) / "tiny.json"
        path.write_text(json.dumps(spec))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(150):
                if server.started or not thread.is_alive():
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("API thử chưa sẵn sàng")
            run("-m", "unittest", "discover", "-s", "tests", "-p", "test_tv3_api.py",
                "-v", TV3_API_SPEC=str(path))
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def main():
    password = secrets.token_hex(16)
    with ExitStack() as stack:
        mongo = "mongodb://" + stack.enter_context(temporary_db("mongo:8.0", 27017))
        bolt = "bolt://" + stack.enter_context(temporary_db(
            "neo4j:5.26-community", 7687, "-e", "NEO4J_AUTH=neo4j/" + password,
            "-e", "NEO4J_server_memory_heap_initial__size=256m",
            "-e", "NEO4J_server_memory_heap_max__size=384m",
            "-e", "NEO4J_server_memory_pagecache_size=128m"))
        os.environ.update(MONGO_URI=mongo, MONGO_DB="tiny_api", NEO4J_URI=bolt,
                          NEO4J_USER="neo4j", NEO4J_PASSWORD=password)
        wait_for_databases(mongo, bolt, password)
        run("seed/run.py", "--size", "tiny", "--seed", "42", "--load", "--baseline")
        run("seed/load_neo4j.py", "--friends-csv", "seed/out/tiny-42/friendships.csv")
        check_http()
    print("T8 đạt trên MongoDB đơn và Neo4j tạm. Cần kiểm tra thêm trên cụm phân mảnh.")


if __name__ == "__main__":
    main()
