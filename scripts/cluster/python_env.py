"""Chạy lệnh Python với thông số của cluster.env, không ghi đè tệp .env."""
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]


def read_settings(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.strip().partition("=")
        if not sep or key in values:
            raise ValueError("Kiểm tra khóa lặp hoặc dòng chưa đúng định dạng trong cluster.env")
        values[key] = value.strip().strip('"').strip("'")
    return values


def connection(cfg):
    def address(i):
        host = cfg[f"NODE{i}_ADDR"]
        return "127.0.0.1" if host == "host-gateway" else host

    hosts = ",".join(f"{address(i)}:{cfg[f'NODE{i}_MONGOS_PORT']}" for i in (1, 2, 3))
    name = cfg.get("MONGO_DB", "socialdb")
    user = quote(cfg["MONGO_APP_USER"], safe="")
    password = quote(cfg["MONGO_APP_PASSWORD"], safe="")
    uri = f"mongodb://{user}:{password}@{hosts}/{name}?authSource=admin&w=majority"
    def bolt(i):
        default = cfg.get("NEO4J_BOLT_PORT", "7687") if i == 1 else "7687"
        return f"bolt://{address(i)}:{cfg.get(f'NODE{i}_NEO4J_BOLT_PORT', default)}"

    env = dict(MONGO_URI=uri, MONGO_DB=name, NEO4J_USER=cfg.get("NEO4J_USER", "neo4j"),
               NEO4J_PASSWORD=cfg["NEO4J_PASSWORD"], NEO4J_URI=bolt(1))
    # Neo4j nhân bản trên cả 3 máy (mặc định). NEO4J_REPLICAS=0 trong cluster.env: chỉ dùng Neo4j node1.
    if cfg.get("NEO4J_REPLICAS", "1") != "0":
        env["NEO4J_URIS"] = ",".join(bolt(i) for i in (1, 2, 3))
    return env


def main():
    if len(sys.argv) < 2:
        raise SystemExit("Cần tên script Python hoặc -m tên_module")
    cfg = read_settings(ROOT / "docker/cluster.env")
    env = {**os.environ, **connection(cfg)}
    return subprocess.run([sys.executable, *sys.argv[1:]], cwd=ROOT, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
