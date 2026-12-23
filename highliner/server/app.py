import os
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from highliner.core import config
from highliner.core.localized_slugs import canonical_public_path
from highliner.core.telemetry import (
    SlowRequestMiddleware,
    api_paths,
    init_posthog,
    init_sentry,
    shutdown_telemetry,
)
from highliner.server import seo
from highliner.server.repositories.collections import CollectionConnectionPool
from highliner.server.router import (
    anchors,
    collections,
    countries,
    density,
    feedback,
    health,
    regions,
    restrictions,
    rig_reports,
    subscribe,
    zones,
)
from highliner.server.seo_html import apply_route_body
from highliner.server.seo_pages import (
    collection_exists,
    country_exists,
    not_found_response,
)

_API_PREFIXES = (
    "/countries", "/regions", "/collections", "/zones", "/density",
    "/anchors", "/restrictions", "/feedback", "/subscribe", "/rig-reports",
    "/health", "/openapi.json", "/docs", "/redoc",
)
_HTML_CACHE = {"Cache-Control": "no-cache"}
_ASSET_CACHE = {"Cache-Control": "public, max-age=31536000, immutable"}


def _frontend_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


def _methodology_html(index_html: Path, path: str, app: FastAPI) -> str:
    lang, metadata = seo.methodology_metadata(path)
    document = seo.inject_metadata(index_html.read_text(), lang, metadata)
    return apply_route_body(document, app, path)


def _geoapify_meta() -> str:
    geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
    if not geoapify_key:
        return ""
    return (
        '<meta name="highliner-geoapify-key" '
        f'content="{escape(geoapify_key, quote=True)}">'
    )


def _html_response(html: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(html, status_code=status_code, headers=_HTML_CACHE)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        app.state.collection_connections.close()
        shutdown_telemetry()


def _inject_shell(
    index_html: Path, html: str | None, app: FastAPI, path: str,
) -> str:
    if html is None:
        lang, metadata = seo.home_metadata()
        html = seo.inject_metadata(
            index_html.read_text(encoding="utf-8"), lang, metadata,
        )
        html = apply_route_body(html, app, path)
    geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
    if not geoapify_key:
        return html
    return html.replace("</head>", f"{_geoapify_meta()}</head>", 1)


def _shell_response(
    index_html: Path, html: str | None, app: FastAPI, path: str,
) -> Response:
    return _html_response(_inject_shell(index_html, html, app, path))


def _public_page_missing(app: FastAPI, path: str) -> bool:
    country = seo.parse_map_path(path)
    if country is not None:
        return not country_exists(app.state.data_dir, country)
    parsed = seo.parse_collection_path(path)
    if parsed is None:
        return False
    return not collection_exists(
        app.state.data_dir, app.state.collection_connections,
        parsed["country"], parsed["kind"], parsed["region"],
    )


def _is_api_path(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/")
               for prefix in _API_PREFIXES)


class CachedStaticFiles(StaticFiles):
    async def get_response(
        self, path: str, scope: MutableMapping[str, Any],
    ) -> Response:
        response = await super().get_response(path, scope)
        if path.startswith("assets/") and response.status_code == 200:
            response.headers.update(_ASSET_CACHE)
        elif "text/html" in response.headers.get("content-type", ""):
            response.headers.update(_HTML_CACHE)
        return response


def _mount_frontend(app: FastAPI) -> None:
    frontend_dir = _frontend_dir()
    index_html = frontend_dir / "index.html"
    if index_html.is_file():
        def map_shell(request: Request) -> Response:
            if _public_page_missing(request.app, request.url.path):
                return not_found_response()
            geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
            html = seo.render_public_html(
                index_html, request.app, request.url.path, geoapify_key,
            )
            return _shell_response(
                index_html, html, request.app, request.url.path,
            )

        collection_routes = (
            "/map/{country}/collections",
            "/en/map/{country}/collections",
            "/ca/mapa/{country}/colleccions",
            "/es/mapa/{country}/colecciones",
        )
        paths = ["/", "/index.html", "/map/{country}"]
        for route in collection_routes:
            detail = route + "/{kind}/{region}"
            paths.extend((detail, detail + "/{item_id}"))
        for path in paths:
            app.add_api_route(path, map_shell, methods=["GET", "HEAD"],
                              include_in_schema=False)
    if frontend_dir.exists():
        app.mount("/", CachedStaticFiles(directory=frontend_dir, html=True),
                  name="frontend")


def _register_seo_routes(app: FastAPI) -> None:
    # For SEO: make crawler rules and the sitemap discoverable at standard paths.
    def robots() -> PlainTextResponse:
        return PlainTextResponse(
            "User-agent: *\n"
            "Disallow: /countries\n"
            "Disallow: /regions\n"
            "Disallow: /collections\n"
            "Disallow: /zones\n"
            "Disallow: /density\n"
            "Disallow: /anchors\n"
            "Disallow: /restrictions\n"
            f"Sitemap: {seo.CANONICAL_ORIGIN}/sitemap.xml\n"
        )

    def sitemap(request: Request) -> Response:
        return Response(
            content=seo.cached_sitemap_xml(request.app),
            media_type="application/xml",
            headers={"Cache-Control": "public, max-age=3600"},
        )

    # For SEO: serve a crawler-complete document for each explicit public route.
    def methodology_shell(path: str) -> HTMLResponse:
        index_html = _frontend_dir() / "index.html"
        if not index_html.is_file():
            raise HTTPException(status_code=404)
        return _html_response(_methodology_html(index_html, path, app))

    # For SEO: close over each path so a query string cannot alter its
    # canonical metadata.
    def methodology_endpoint(path: str) -> Callable[[], HTMLResponse]:
        def endpoint() -> HTMLResponse:
            return methodology_shell(path)

        return endpoint

    for path in seo.METHODOLOGY_PATHS:
        app.add_api_route(path, methodology_endpoint(path),
                          include_in_schema=False)
    app.add_api_route("/robots.txt", robots, include_in_schema=False)
    app.add_api_route("/sitemap.xml", sitemap, methods=["GET", "HEAD"],
                      include_in_schema=False)


def _register_seo_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def canonicalize_public_path(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method in {"GET", "HEAD"}:
            canonical = canonical_public_path(request.url.path)
            if canonical != request.url.path:
                return RedirectResponse(
                    str(request.url.replace(path=canonical)), status_code=301,
                )
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def html_not_found(
        request: Request, exc: StarletteHTTPException,
    ) -> Response:
        if exc.status_code == 404 and not _is_api_path(request.url.path):
            return not_found_response()
        return await http_exception_handler(request, exc)


def create_app(data_dir: Path | None = None) -> FastAPI:
    data_dir = Path(data_dir or config.DATA_DIR)

    # Both no-op unless the corresponding credential is configured, so a dev
    # machine sends nothing.
    init_sentry(config.settings)
    init_posthog(config.settings)

    app = FastAPI(title="Highliner Finder", lifespan=_lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # App-wide state the routers read via highliner.server.router.deps.
    app.state.data_dir = data_dir
    app.state.collection_connections = CollectionConnectionPool()
    app.state.sitemap_lock = Lock()
    app.state.sitemap_cache = None

    for module in (health, countries, regions, collections, zones, anchors, density,
                   restrictions, feedback, subscribe, rig_reports):
        app.include_router(module.router)

    _register_seo_routes(app)
    _register_seo_handlers(app)

    # After include_router, so the known-path set covers every API route and
    # collapses everything else (static assets, 404s) to "other".
    app.add_middleware(
        SlowRequestMiddleware,
        threshold_ms=config.settings.slow_request_ms,
        environment=config.settings.environment,
        known_paths=api_paths(app),
    )

    _mount_frontend(app)

    return app


app = create_app()
