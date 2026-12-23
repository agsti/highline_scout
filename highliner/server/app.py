import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from highliner.core import config
from highliner.core.localized_slugs import canonical_country_path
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


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        app.state.collection_connections.close()
        shutdown_telemetry()


def _home_html(index_html: Path, app: FastAPI, geoapify_key: str) -> str:
    document = apply_route_body(
        index_html.read_text(encoding="utf-8"), app, "/",
    )
    if not geoapify_key:
        return document
    return document.replace("</head>", f"{_geoapify_meta()}</head>", 1)


def _shell_response(index_html: Path, html: str | None) -> Response:
    geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
    if html is None:
        if not geoapify_key:
            return FileResponse(index_html)
        shell = index_html.read_text(encoding="utf-8").replace(
            "</head>", f"{_geoapify_meta()}</head>", 1,
        )
        return HTMLResponse(shell, headers={"Cache-Control": "no-cache"})
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


def _mount_frontend(app: FastAPI) -> None:
    frontend_dir = _frontend_dir()
    index_html = frontend_dir / "index.html"
    if index_html.is_file():
        def map_shell(request: Request) -> Response:
            canonical = canonical_country_path(request.url.path)
            if canonical != request.url.path:
                return RedirectResponse(
                    str(request.url.replace(path=canonical)), status_code=301,
                )
            geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
            html = seo.render_public_html(
                index_html, request.app, request.url.path, geoapify_key,
            )
            if html is None and request.url.path in ("/", "/index.html"):
                html = _home_html(index_html, request.app, geoapify_key)
                if geoapify_key:
                    return HTMLResponse(
                        html, headers={"Cache-Control": "no-cache"},
                    )
                return HTMLResponse(html)
            return _shell_response(index_html, html)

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
        app.mount("/", StaticFiles(directory=frontend_dir, html=True),
                  name="frontend")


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
        return HTMLResponse(_methodology_html(index_html, path, app))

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
