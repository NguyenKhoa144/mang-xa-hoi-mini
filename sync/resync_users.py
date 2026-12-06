import logging

from app.storage import connect
from sync.sync_service import rebuild


def main():
    logging.basicConfig(level=logging.INFO)
    with connect() as (db, graph):
        rebuild(db, graph)


if __name__ == "__main__":
    main()
