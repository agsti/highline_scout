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
    exclude_in_restriction: list[str] = Field(
        default_factory=list,
        description="Layer IDs to exclude, repeated or comma-separated.",
    )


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
            excluded = sorted({
                layer.strip()
                for value in page.exclude_in_restriction
                for layer in value.split(",")
                if layer.strip()
            })
            result = store.page(kind, region, page.cursor, page.limit, excluded)
        except CollectionChangedError as exc:
            raise HTTPException(
                409, "Collection changed. Restart from the first page.",
            ) from exc
    if result is None:
        raise HTTPException(404, "Collection not found")
    return result


@router.get("/collections/{kind}/{region}/map")
def collection_map(
    request: Request, kind: str, region: str,
    country: Annotated[str, Query(pattern=_COUNTRY)] = config.DEFAULT_COUNTRY,
) -> dict[str, Any]:
    with open_collections(
        Path(request.app.state.data_dir) / country,
        request.app.state.collection_connections,
    ) as store:
        points = store.map_points(kind, region) if store else None
    if points is None:
        raise HTTPException(404, "Collection not found")
    return points


@router.get("/collections/{kind}/{region}/{item_id}")
def collection_item(
    request: Request, kind: str, region: str, item_id: str,
    country: Annotated[str, Query(pattern=_COUNTRY)] = config.DEFAULT_COUNTRY,
) -> dict[str, Any]:
    with open_collections(
        Path(request.app.state.data_dir) / country,
        request.app.state.collection_connections,
    ) as store:
        item = store.item(kind, region, item_id) if store else None
    if item is None:
        raise HTTPException(404, "Collection item not found")
    return item
