"""Read collection metadata and pages from the published SQLite database."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from stat import S_ISREG
from threading import Lock
from typing import Any

from highliner.core.collection_map import collection_map
from highliner.core.collections import COLLECTIONS_DB, EXPOSURE_ZONE_LIMIT


class CollectionChangedError(Exception):
    """The cursor belongs to a different snapshot."""


def _open(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False,
    )
    db.row_factory = sqlite3.Row
    return db


@dataclass(frozen=True)
class _IdleConnection:
    path: Path
    file_id: tuple[int, int]
    db: sqlite3.Connection


class CollectionConnectionPool:
    """Hold a small number of idle readers across countries in this process."""

    _MAX_IDLE = 8

    def __init__(self) -> None:
        self._idle: list[_IdleConnection] = []
        self._lock = Lock()

    def _take(
        self, path: Path, file_id: tuple[int, int] | None,
    ) -> sqlite3.Connection | None:
        with self._lock:
            for index in reversed(range(len(self._idle))):
                entry = self._idle[index]
                if entry.path == path:
                    self._idle.pop(index)
                    if entry.file_id == file_id:
                        return entry.db
                    entry.db.close()
        return None

    def _keep(self, entry: _IdleConnection) -> None:
        with self._lock:
            if len(self._idle) >= self._MAX_IDLE:
                self._idle.pop(0).db.close()
            self._idle.append(entry)

    def close(self) -> None:
        with self._lock:
            for entry in self._idle:
                entry.db.close()
            self._idle.clear()

    @contextmanager
    def connect(self, path: Path) -> Iterator[sqlite3.Connection | None]:
        file_id = _file_id(path)
        db = self._take(path, file_id)
        if file_id is None:
            yield None
            return
        if db is None:
            db = _open(path)
        try:
            db.execute("BEGIN")
            yield db
        finally:
            try:
                db.rollback()
            except sqlite3.Error:
                db.close()
            else:
                self._keep(_IdleConnection(path, file_id, db))


def _file_id(path: Path) -> tuple[int, int] | None:
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return (info.st_dev, info.st_ino) if S_ISREG(info.st_mode) else None


def _matching_enrichment(db: sqlite3.Connection, snapshot_id: str) -> bool:
    # The ETL may be initializing the enrichment database on its first run.
    if db.execute(
        "SELECT 1 FROM sqlite_master "
        "WHERE name = 'enriched_snapshot' AND type = 'table'"
    ).fetchone() is None:
        return False
    return db.execute(
        "SELECT 1 FROM enriched_snapshot WHERE snapshot_id = ?", (snapshot_id,),
    ).fetchone() is not None


@dataclass(frozen=True)
class CollectionStore:
    db: sqlite3.Connection
    snapshot_id: str
    has_enrichment: bool

    def summaries(self) -> list[dict[str, Any]]:
        covers = {}
        if self.has_enrichment:
            covers = {
                (row["kind"], row["region"]): row for row in self.db.execute("""
                    SELECT kind, region, image_url, image_source, image_creator,
                           image_license, image_license_url
                    FROM collection_cover WHERE snapshot_id = ?
                """, (self.snapshot_id,))
            }
        rows = self.db.execute(
            "SELECT * FROM collection ORDER BY name COLLATE NOCASE, kind, region"
        )
        stats = self._all_zone_stats()
        return [
            _summary(
                row, _cover(covers.get((row["kind"], row["region"]))),
                stats.get((row["kind"], row["region"])),
            )
            for row in rows
        ]

    def _zone_enrichment(self, rows: list[sqlite3.Row]) -> dict[str, dict[str, Any]]:
        if not rows or not self.has_enrichment:
            return {}
        zone_ids = [row["zone_id"] for row in rows]
        fields = ", ".join("?" for _ in zone_ids)
        return {
            row["zone_id"]: dict(row) for row in self.db.execute(
                f"SELECT * FROM zone_enrichment WHERE zone_id IN ({fields})", zone_ids,
            )
        }

    def page(
        self, kind: str, region: str, cursor: str | None, limit: int,
        excluded_layers: list[str],
    ) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT * FROM collection WHERE kind = ? AND region = ?", (kind, region),
        ).fetchone()
        if row is None:
            return None
        after = self._position(cursor)
        total_limit = EXPOSURE_ZONE_LIMIT if kind == "exposure" else limit + 1
        start = 0 if kind == "exposure" else after
        # Select the highest-ranked eligible zones before applying the page cursor.
        rows = self.db.execute("""
            SELECT position, zone_id, zone FROM (
                SELECT position, zone_id, zone FROM collection_zone
                WHERE kind = ? AND region = ? AND position > ?
                AND (NOT ? OR NOT EXISTS (
                    SELECT 1
                    FROM json_each(zone, '$.properties.restriction_layers') AS layer
                    JOIN json_each(?) AS excluded ON excluded.value = layer.value
                ))
                ORDER BY position LIMIT ?
            )
            WHERE position > ?
            ORDER BY position LIMIT ?
        """, (kind, region, start, bool(excluded_layers), json.dumps(excluded_layers),
              total_limit, after,
              limit + 1)).fetchall()
        page = rows[:limit]
        extra = self._zone_enrichment(page)
        cover = self._collection_cover(kind, region)
        return {
            **_summary(
                row, dict(cover) if cover else None, self._zone_stats(kind, region),
            ),
            "zones": [
                _item(member, extra)
                for member in page
            ],
            "next_cursor": (
                f"{self.snapshot_id}:{page[-1]['position']}"
                if len(rows) > limit else None
            ),
        }

    def map_points(self, kind: str, region: str) -> dict[str, Any] | None:
        key = (kind, region)
        if self.db.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE name = 'collection_map' AND type = 'table'"
        ).fetchone():
            stored = self.db.execute(
                "SELECT points FROM collection_map WHERE kind = ? AND region = ?", key,
            ).fetchone()
            if stored is not None:
                points: dict[str, Any] = json.loads(stored["points"])
                return points

        if self.db.execute(
            "SELECT 1 FROM collection WHERE kind = ? AND region = ?", key,
        ).fetchone() is None:
            return None
        rows = self.db.execute("""
            SELECT position, zone_id, zone FROM collection_zone
            WHERE kind = ? AND region = ? ORDER BY position
        """, key)
        return collection_map(
            (row["position"], row["zone_id"], json.loads(row["zone"])) for row in rows
        )

    def item(self, kind: str, region: str, item_id: str) -> dict[str, Any] | None:
        row = self.db.execute("""
            SELECT position, zone_id, zone FROM collection_zone
            WHERE kind = ? AND region = ? AND zone_id = ?
            ORDER BY position LIMIT 1
        """, (kind, region, item_id)).fetchone()
        return _item(row, self._zone_enrichment([row])) if row else None

    def _all_zone_stats(self) -> dict[tuple[str, str], dict[str, Any]]:
        rows = self.db.execute("""
            SELECT kind, region, COUNT(*) AS zone_count,
                   MAX(json_extract(zone, '$.properties.height_max')) AS max_exposure_m,
                   MAX(json_extract(zone, '$.properties.length_max')) AS max_length_m
            FROM collection_zone
            GROUP BY kind, region
        """)
        return {
            (row["kind"], row["region"]): _stats_payload(row) for row in rows
        }

    def _zone_stats(self, kind: str, region: str) -> dict[str, Any]:
        row = self.db.execute("""
            SELECT COUNT(*) AS zone_count,
                   MAX(json_extract(zone, '$.properties.height_max')) AS max_exposure_m,
                   MAX(json_extract(zone, '$.properties.length_max')) AS max_length_m
            FROM collection_zone
            WHERE kind = ? AND region = ?
        """, (kind, region)).fetchone()
        return _stats_payload(row)

    def _collection_cover(self, kind: str, region: str) -> sqlite3.Row | None:
        if not self.has_enrichment:
            return None
        cover: sqlite3.Row | None = self.db.execute("""
            SELECT image_url, image_source, image_creator, image_license,
                   image_license_url
            FROM collection_cover WHERE kind = ? AND region = ? AND snapshot_id = ?
        """, (kind, region, self.snapshot_id)).fetchone()
        return cover

    def _position(self, cursor: str | None) -> int:
        if cursor is None:
            return 0
        snapshot_id, position = cursor.split(":")
        if snapshot_id != self.snapshot_id:
            raise CollectionChangedError
        return int(position)


def _item(row: sqlite3.Row, enrichment: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": row["zone_id"], "position": row["position"],
        "zone": json.loads(row["zone"]), "enrichment": enrichment.get(row["zone_id"]),
    }


def _stats_payload(row: sqlite3.Row | None) -> dict[str, Any]:
    if row is None:
        return {"zone_count": 0, "max_exposure_m": None, "max_length_m": None}
    exposure = row["max_exposure_m"]
    length = row["max_length_m"]
    return {
        "zone_count": int(row["zone_count"] or 0),
        "max_exposure_m": None if exposure is None else float(exposure),
        "max_length_m": None if length is None else float(length),
    }


def _summary(
    row: sqlite3.Row, cover: dict[str, Any] | None,
    stats: dict[str, Any] | None = None,
) -> dict[str, Any]:
    image = cover if cover and cover["image_url"] else {"image_url": row["image_url"]}
    names = json.loads(row["names"]) if "names" in row.keys() else {}
    payload = {
        "kind": row["kind"], "region": row["region"],
        "name": names.get("en", row["name"]), "names": names,
        "center": [row["center_lon"], row["center_lat"]],
        "image": image if image["image_url"] else None,
    }
    payload.update(stats or {
        "zone_count": 0, "max_exposure_m": None, "max_length_m": None,
    })
    return payload


def _cover(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    cover = dict(row)
    del cover["kind"], cover["region"]
    return cover


@contextmanager
def open_collections(
    country: Path, pool: CollectionConnectionPool,
) -> Iterator[CollectionStore | None]:
    with pool.connect(country / COLLECTIONS_DB) as db:
        if db is None:
            yield None
            return
        snapshot_id, = db.execute("SELECT snapshot_id FROM snapshot").fetchone()
        yield CollectionStore(db, snapshot_id, _matching_enrichment(db, snapshot_id))
