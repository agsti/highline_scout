import os
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError

from highliner.server.repositories.rig_reports import save_report

router = APIRouter()


class ReportLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)


@lru_cache
def _engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


@router.post("/rig-reports", status_code=204)
def report_location(location: ReportLocation, request: Request) -> Response:
    url = os.environ.get("HIGHLINER_DATABASE_URL")
    if not url:
        directory = request.app.state.data_dir
        directory.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{directory / 'rig-reports.sqlite3'}"
    client = request.client.host if request.client else "unknown"
    try:
        accepted = save_report(_engine(url), round(location.longitude, 4),
                               round(location.latitude, 4), client)
    except OperationalError as error:
        raise HTTPException(503, "Report storage unavailable") from error
    if not accepted:
        raise HTTPException(429, "Too many rig reports")
    return Response(status_code=204)
