import logging
from functools import partial
from threading import Event

from bson.json_util import CANONICAL_JSON_OPTIONS, dumps
from neo4j.exceptions import DriverError, Neo4jError
from pymongo.errors import AutoReconnect, OperationFailure, PyMongoError
from pymongo.read_concern import ReadConcern

from app.cypher import queries
from app.storage import connect, cypher
from seed.load_neo4j import CYPHER_CONSTRAINT, batched

CHECKPOINT = "users"
FIELDS = {"userId": 1, "username": 1}
LOG = logging.getLogger(__name__)


def save_checkpoint(db, **position):
    db.sync_checkpoints.replace_one({"_id": CHECKPOINT}, position, upsert=True)


def mongo_id(key):
    return dumps(key, json_options=CANONICAL_JSON_OPTIONS, sort_keys=True)


def user_row(user):
    return {"userId": user["userId"], "username": user.get("username"), "mongoId": mongo_id(user["_id"])}


def rebuild(db, graph, *, prune=True):
    users = db.users.with_options(read_concern=ReadConcern("majority"))
    anchor = db.command(
        "find", "users", limit=1, singleBatch=True, projection={"_id": 1},
        readConcern={"level": "majority"},
    )["operationTime"]

    # Tạo ràng buộc, chỉ mục và đối chiếu theo lô có thể lâu hơn truy vấn HTTP.
    run_query = partial(cypher, graph, timeout=60)
    run_query(CYPHER_CONSTRAINT, write=True)
    run_query(queries.SYNC_INDEX, write=True)
    seen = set()
    for batch in batched(users.find({}, FIELDS), 500):
        rows = [user_row(user) for user in batch]
        run_query(queries.SYNC_USERS, write=True, rows=rows)
        seen.update(row["userId"] for row in rows)

    stale = (row["userId"] for row in run_query(queries.GRAPH_USER_IDS) if row["userId"] not in seen)
    for ids in batched(stale, 500):
        if not prune:
            raise RuntimeError("Neo4j có hồ sơ vắng mặt trong MongoDB. Kiểm tra lại hai CSDL trước khi đồng bộ.")
        run_query(queries.PRUNE_USERS, write=True, ids=ids)

    # Replay from before the scan so changes made during it are picked up too.
    save_checkpoint(db, at=anchor)
    LOG.info("Đã đối chiếu %s hồ sơ từ MongoDB.", len(seen))


def apply_event(users, graph, event):
    key = event["documentKey"]["_id"]
    if event["operationType"] == "delete":
        cypher(graph, queries.DELETE_USER, write=True, mongo_id=mongo_id(key))
        return
    current = users.find_one({"_id": key}, FIELDS)
    if current is None:
        cypher(graph, queries.DELETE_USER, write=True, mongo_id=mongo_id(key))
    else:
        cypher(graph, queries.SYNC_USERS, write=True, rows=[user_row(current)])


def consume(db, graph, *, stop, on_status, prune):
    checkpoint = db.sync_checkpoints.find_one({"_id": CHECKPOINT})
    if checkpoint is None:
        rebuild(db, graph, prune=prune)
        checkpoint = db.sync_checkpoints.find_one({"_id": CHECKPOINT})
    position = (
        {"resume_after": checkpoint["token"]} if "token" in checkpoint
        else {"start_at_operation_time": checkpoint["at"]}
    )
    users = db.users.with_options(read_concern=ReadConcern("majority"))
    with users.watch(max_await_time_ms=1000, **position) as stream:
        LOG.info("Change Stream đang theo dõi MongoDB users.")
        on_status("watching")
        while not stop.is_set() and stream.alive:
            event = stream.try_next()
            if event is None:
                continue
            if event["operationType"] not in {"insert", "update", "replace", "delete"}:
                raise RuntimeError("Collection users đã thay đổi cấu trúc. Kiểm tra dữ liệu rồi chạy resync_users.")
            apply_event(users, graph, event)
            # A replay must be safe if the process stops between the Neo4j commit and this write.
            save_checkpoint(db, token=event["_id"])


def run(db, graph, *, stop=None, on_status=lambda status: None, prune=True):
    stop = stop or Event()
    while not stop.is_set():
        try:
            consume(db, graph, stop=stop, on_status=on_status, prune=prune)
        except PyMongoError as exc:
            if isinstance(exc, OperationFailure) and exc.code == 286:
                LOG.error("Oplog đã hết lịch sử từ checkpoint. Kiểm tra dữ liệu rồi chạy resync_users.")
                raise
            if not (exc.timeout or isinstance(exc, AutoReconnect)):
                raise
            LOG.warning("MongoDB chưa sẵn sàng, thử lại từ checkpoint.")
        except (DriverError, Neo4jError) as exc:
            if not exc.is_retryable():
                raise
            LOG.warning("Neo4j chưa sẵn sàng, thử lại từ checkpoint.")
        on_status("retrying")
        stop.wait(2)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        with connect() as (db, graph):
            run(db, graph)
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    main()
