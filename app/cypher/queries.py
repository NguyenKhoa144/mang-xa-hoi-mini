FRIENDS = """
MATCH (u:User {userId: $user_id})
CALL (u) {
    MATCH (u)-[:FRIEND]-(f:User)
    WITH DISTINCT f.userId AS friend_id
    ORDER BY friend_id
    LIMIT $limit
    RETURN collect(friend_id) AS friends
}
RETURN friends
"""

SUGGESTIONS = """
MATCH (u:User {userId: $user_id})-[:FRIEND]-(f:User)-[:FRIEND]-(s:User)
WHERE s <> u AND NOT (u)-[:FRIEND]-(s)
RETURN s.userId AS userId, count(DISTINCT f) AS mutualFriends
ORDER BY mutualFriends DESC, userId
LIMIT $limit
"""

SHORTEST_PATH = """
MATCH (a:User {userId: $user_id}), (b:User {userId: $other_id})
WITH a, b WHERE a <> b
MATCH p = shortestPath((a)-[:FRIEND*]-(b))
RETURN [u IN nodes(p) | u.userId] AS path, length(p) AS distance
"""

MOST_FRIENDS = """
MATCH (u:User)
OPTIONAL MATCH (u)-[:FRIEND]-(f:User)
RETURN u.userId AS userId, count(DISTINCT f) AS friendCount
ORDER BY friendCount DESC, userId
LIMIT $limit
"""

ADD_FRIEND = """
MATCH (a:User {userId: $low}), (b:User {userId: $high})
MERGE (a)-[f:FRIEND]-(b)
ON CREATE SET f.since = datetime()
RETURN a.userId AS low, b.userId AS high
"""

GRAPH_USERS = "MATCH (u:User) RETURN u.userId AS userId, u.username AS username"
USER_EXISTS = "MATCH (u:User {userId: $user_id}) RETURN u.userId AS userId"
GRAPH_USER_IDS = "MATCH (u:User) RETURN u.userId AS userId"

SYNC_USERS = """
UNWIND $rows AS r
MERGE (u:User {userId: r.userId})
SET u.username = r.username, u.mongoId = r.mongoId
"""

DELETE_USER = "MATCH (u:User {mongoId: $mongo_id}) DETACH DELETE u"
PRUNE_USERS = "MATCH (u:User) WHERE u.userId IN $ids DETACH DELETE u"
SYNC_INDEX = "CREATE INDEX user_mongoId IF NOT EXISTS FOR (u:User) ON (u.mongoId)"

SYNC_FRIENDS = """
UNWIND $rows AS r
MATCH (a:User {userId: r.low}), (b:User {userId: r.high})
MERGE (a)-[f:FRIEND]-(b)
ON CREATE SET f.since = r.since
RETURN count(f) AS n
"""

GRAPH_FRIENDS = """
MATCH (a:User)-[:FRIEND]-(b:User) WHERE a.userId < b.userId
RETURN DISTINCT a.userId AS low, b.userId AS high
"""

DELETE_FRIENDS = """
UNWIND $rows AS r
MATCH (a:User {userId: r.low})-[f:FRIEND]-(b:User {userId: r.high})
DELETE f
"""
