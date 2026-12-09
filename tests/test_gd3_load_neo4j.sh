#!/usr/bin/env bash
# Uses only its own disposable containers. No access to the group's database.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
mongo=""; graph=""
cleanup() {
  if [[ -n "$graph" ]]; then docker rm -fv "$graph" >/dev/null || true; fi
  if [[ -n "$mongo" ]]; then docker rm -fv "$mongo" >/dev/null || true; fi
  rm -rf "$work"
}
trap cleanup EXIT
password=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
mongo=$(docker run -d -p 127.0.0.1::27017 mongo:8.0)
graph=$(docker run -d -p 127.0.0.1::7687 -e "NEO4J_AUTH=neo4j/$password" neo4j:5.26)
export MONGO_URI="mongodb://$(docker port "$mongo" 27017/tcp)"
export MONGO_DB=socialdb_test
export NEO4J_URI="bolt://$(docker port "$graph" 7687/tcp)"
export NEO4J_USER=neo4j NEO4J_PASSWORD="$password"
query() { docker exec "$graph" cypher-shell -u neo4j -p "$password" --format plain "$1"; }
for _ in $(seq 1 90); do if query 'RETURN 1' >/dev/null 2>&1; then break; fi; sleep 2; done
query 'RETURN 1' >/dev/null
n=${N_USERS:-5000}
pairs=${N_PAIRS:-25000}
python3 tests/gen_fixture.py "$n" "$pairs" "$work/friends.csv"
for pass in 1 2; do
  python3 seed/load_neo4j.py --friends-csv "$work/friends.csv"
  [[ $(query 'MATCH (u:User) RETURN count(u)' | tail -1) == "$n" ]]
  [[ $(query 'MATCH ()-[r:FRIEND]->() RETURN count(r)' | tail -1) == "$pairs" ]]
  [[ $(query 'MATCH (a)-[:FRIEND]->(b) WHERE a.userId>=b.userId RETURN count(*)' | tail -1) == 0 ]]
  echo "PASS GĐ3 lượt $pass"
done
