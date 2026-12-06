import json

from app.cypher import queries
from app.storage import connect, cypher


def differences(db, graph):
    mongo = {
        user["userId"]: user.get("username")
        for user in db.users.find({}, {"_id": 0, "userId": 1, "username": 1})
    }
    neo = {user["userId"]: user["username"] for user in cypher(graph, queries.GRAPH_USERS)}
    return {
        "missingInNeo4j": sorted(mongo.keys() - neo.keys()),
        "extraInNeo4j": sorted(neo.keys() - mongo.keys()),
        "usernameMismatch": sorted(uid for uid in mongo.keys() & neo.keys() if mongo[uid] != neo[uid]),
    }


def main():
    with connect() as (db, graph):
        diff = differences(db, graph)
        print(json.dumps(diff, indent=2))
        return int(any(diff.values()))


if __name__ == "__main__":
    raise SystemExit(main())
