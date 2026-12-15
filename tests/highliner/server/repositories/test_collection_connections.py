import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from highliner.server.repositories.collections import CollectionConnectionPool


def _write_snapshot(path: Path, snapshot_id: str) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE snapshot (snapshot_id TEXT)")
        db.execute("INSERT INTO snapshot VALUES (?)", (snapshot_id,))


def test_reuses_readers_across_threads_without_sharing_an_active_connection(
    tmp_path: Path,
) -> None:
    path = tmp_path / "collections.sqlite3"
    _write_snapshot(path, "old")
    pool = CollectionConnectionPool()

    def read() -> sqlite3.Connection:
        with pool.connect(path) as db:
            assert db is not None
            assert db.execute("SELECT snapshot_id FROM snapshot").fetchone()[0] == "old"
            return db

    with ThreadPoolExecutor(max_workers=1) as executor:
        with pool.connect(path) as active:
            assert active is not None
            assert executor.submit(read).result() is not active
        assert executor.submit(read).result() is active
    assert not active.in_transaction
    pool.close()
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        active.execute("SELECT 1")


def test_reopens_replaced_database_file(tmp_path: Path) -> None:
    path = tmp_path / "collections.sqlite3"
    _write_snapshot(path, "old")
    pool = CollectionConnectionPool()
    with pool.connect(path) as old:
        assert old is not None
        assert old.execute("SELECT snapshot_id FROM snapshot").fetchone()[0] == "old"

    replacement = tmp_path / "replacement.sqlite3"
    _write_snapshot(replacement, "new")
    replacement.replace(path)
    with pool.connect(path) as new:
        assert new is not None
        assert new is not old
        assert new.execute("SELECT snapshot_id FROM snapshot").fetchone()[0] == "new"
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        old.execute("SELECT 1")
    pool.close()


def test_evicts_oldest_idle_connection_at_the_pool_limit(tmp_path: Path) -> None:
    pool = CollectionConnectionPool()
    first_path = tmp_path / "first.sqlite3"
    _write_snapshot(first_path, "first")
    with pool.connect(first_path) as first:
        assert first is not None
    for index in range(8):
        path = tmp_path / f"{index}.sqlite3"
        _write_snapshot(path, str(index))
        with pool.connect(path) as db:
            assert db is not None
    with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
        first.execute("SELECT 1")
    pool.close()
