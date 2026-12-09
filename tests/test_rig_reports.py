from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from highliner.server.app import create_app
from highliner.server.repositories.rig_reports import RigReport


def test_reports_enforce_quota_across_concurrent_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("HIGHLINER_DATABASE_URL", raising=False)
    with TestClient(create_app(tmp_path)) as client:
        def report(lon: int) -> int:
            response = client.post("/rig-reports", json={
                "longitude": lon, "latitude": 42,
            })
            return int(response.status_code)

        assert report(181) == 422
        assert report(0) == report(0) == 204
        with ThreadPoolExecutor(6) as pool:
            codes = list(pool.map(report, range(1, 7)))
        assert sorted(codes) == [204] * 4 + [429] * 2

    engine = create_engine(f"sqlite:///{tmp_path}/rig-reports.sqlite3")
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(RigReport)) == 5
    engine.dispose()
