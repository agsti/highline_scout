"""Expose collection summaries and pages of their ordered zones."""

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from highliner.core import config
from highliner.server.repositories.collections import (
    CollectionChangedError,
    open_collections,
)

router = APIRouter()
_COUNTRY = r"^[a-zA-Z0-9_-]+$"


class CollectionPageQuery(BaseModel):
    country: str = Field(default=config.DEFAULT_COUNTRY, pattern=_COUNTRY)
    cursor: str | None = Field(default=None, pattern=r"^[a-f0-9]{32,64}:[0-9]{1,18}$")
    limit: int = Field(default=20, ge=1, le=100)


@router.get("/collections")
def list_collections(
    request: Request,
    country: Annotated[str, Query(pattern=_COUNTRY)] = config.DEFAULT_COUNTRY,
) -> dict[str, Any]:
    with open_collections(
        Path(request.app.state.data_dir) / country,
        request.app.state.collection_connections,
    ) as store:
        return {"collections": store.summaries() if store else []}


@router.get("/collections/{kind}/{region}")
def collection(
    request: Request, kind: str, region: str,
    page: Annotated[CollectionPageQuery, Query()],
) -> dict[str, Any]:
    with open_collections(
        Path(request.app.state.data_dir) / page.country,
        request.app.state.collection_connections,
    ) as store:
        if store is None:
            raise HTTPException(404, "Collection not found")
        try:
            result = store.page(kind, region, page.cursor, page.limit)
        except CollectionChangedError as exc:
            raise HTTPException(
                409, "Collection changed. Restart from the first page.",
            ) from exc
    if result is None:
        raise HTTPException(404, "Collection not found")
    return result
