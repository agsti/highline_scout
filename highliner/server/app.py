import json
import os
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from highliner.core import config
from highliner.core.telemetry import (
    SlowRequestMiddleware,
    api_paths,
    init_posthog,
    init_sentry,
    shutdown_telemetry,
)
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

# For SEO: the one public origin used in crawler-visible URLs and metadata.
_CANONICAL_ORIGIN = "https://highlinescout.com"
# For SEO: these are the only localized public pages we expose to crawlers.
_METHODOLOGY_PATHS = (
    "/en/how-it-works",
    "/ca/how-it-works",
    "/es/how-it-works",
)
# For SEO: social crawlers require an absolute, production-hosted preview URL.
_SOCIAL_CARD = "https://highlinescout.com/social-card.png"
_SOCIAL_CARD_ALT = "Highline Scout logo on a forest-green background"
_HEAD_TAG_PATTERN = re.compile(
    r"<title\b[^>]*>.*?</title\s*>|<meta\b[^>]*>|<link\b[^>]*>|"
    r"<script\b[^>]*>.*?</script\s*>",
    flags=re.DOTALL | re.IGNORECASE,
)
_METHODOLOGY_METADATA = {
    "/en/how-it-works": (
        "en",
        "How it works | Highline Scout",
        "Find potential highline spots to scout with Highline Scout.",
    ),
    "/ca/how-it-works": (
        "ca",
        "Com funciona | Highline Scout",
        "Descobreix possibles spots de highline per explorar amb Highline Scout.",
    ),
    "/es/how-it-works": (
        "es",
        "Cómo funciona | Highline Scout",
        "Descubre posibles spots de highline para explorar con Highline Scout.",
    ),
}


def _frontend_dir() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


# For SEO: advertise only stable, public URLs; map API and filter URLs stay out.
def _sitemap() -> str:
    urls = (f"{_CANONICAL_ORIGIN}/", *(f"{_CANONICAL_ORIGIN}{path}"
                                         for path in _METHODOLOGY_PATHS))
    entries = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"{entries}</urlset>")


# For SEO: render route-specific metadata before JavaScript runs for crawlers.
def _methodology_metadata(path: str) -> tuple[str, str]:
    lang, title, description = _METHODOLOGY_METADATA[path]
    canonical = f"{_CANONICAL_ORIGIN}{path}"
    alternates = "".join(
        f'<link rel="alternate" hreflang="{alternate_lang}" '
        f'href="{_CANONICAL_ORIGIN}/{alternate_lang}/how-it-works">'
        for alternate_lang in ("ca", "es", "en")
    )
    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "HighlineScout",
        "url": _CANONICAL_ORIGIN + "/",
        "applicationCategory": "TravelApplication",
        "publisher": {"@type": "Organization", "name": "HighlineScout"},
    }, separators=(",", ":"))
    return lang, (
        f"<title>{title}</title>"
        f'<meta name="description" content="{description}">'
        f'<link rel="canonical" href="{canonical}">'
        f"{alternates}"
        '<link rel="alternate" hreflang="x-default" '
        f'href="{_CANONICAL_ORIGIN}/en/how-it-works">'
        f'<meta property="og:title" content="{title}">'
        f'<meta property="og:description" content="{description}">'
        f'<meta property="og:url" content="{canonical}">'
        '<meta property="og:type" content="website">'
        f'<meta property="og:image" content="{_SOCIAL_CARD}">'
        '<meta property="og:image:width" content="1200">'
        '<meta property="og:image:height" content="630">'
        f'<meta property="og:image:alt" content="{_SOCIAL_CARD_ALT}">'
        '<meta name="twitter:card" content="summary_large_image">'
        f'<meta name="twitter:title" content="{title}">'
        f'<meta name="twitter:description" content="{description}">'
        f'<script type="application/ld+json">{json_ld}</script>'
    )


def _is_seo_tag(tag: str) -> bool:
    lower_tag = tag.lower()
    if lower_tag.startswith("<title"):
        return True
    if lower_tag.startswith("<meta"):
        return bool(re.search(
            r"\b(?:name|property)\s*=\s*['\"](?:description|keywords|robots|"
            r"twitter:|og:)", lower_tag))
    if lower_tag.startswith("<link"):
        return bool(re.search(r"\brel\s*=\s*['\"]canonical['\"]", lower_tag)
                    or (re.search(r"\brel\s*=\s*['\"]alternate['\"]", lower_tag)
                        and "hreflang=" in lower_tag))
    return bool(lower_tag.startswith("<script")
                and "application/ld+json" in lower_tag)


# For SEO: replace old SEO tags while preserving Vite's CSS and module scripts.
def _remove_seo_tags(head_content: str) -> str:
    return _HEAD_TAG_PATTERN.sub(
        lambda match: "" if _is_seo_tag(match.group()) else match.group(),
        head_content,
    )


# For SEO: inject localized metadata into the served shell without replacing assets.
def _methodology_html(index_html: Path, path: str) -> str:
    lang, metadata = _methodology_metadata(path)
    document = index_html.read_text()
    document = re.sub(r"<html\b[^>]*>", f'<html lang="{lang}">', document,
                      count=1)
    return re.sub(
        r"(<head\b[^>]*>)(.*?)(</head>)",
        lambda match: (
            f"{match.group(1)}"
            f"{_remove_seo_tags(match.group(2))}"
            f"{metadata}{match.group(3)}"
        ),
        document,
        count=1,
        flags=re.DOTALL | re.IGNORECASE,
    )


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        app.state.collection_connections.close()
        shutdown_telemetry()


def _mount_frontend(app: FastAPI) -> None:
    frontend_dir = _frontend_dir()
    index_html = frontend_dir / "index.html"
    if index_html.is_file():
        def map_shell() -> Response:
            geoapify_key = os.getenv("VITE_GEOAPIFY_API_KEY", "").strip()
            if not geoapify_key:
                return FileResponse(index_html)
            meta = (
                '<meta name="highliner-geoapify-key" '
                f'content="{escape(geoapify_key, quote=True)}">'
            )
            shell = index_html.read_text(encoding="utf-8").replace(
                "</head>", f"{meta}</head>", 1,
            )
            return HTMLResponse(shell, headers={"Cache-Control": "no-cache"})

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
            f"Sitemap: {_CANONICAL_ORIGIN}/sitemap.xml\n"
        )

    def sitemap() -> Response:
        return Response(content=_sitemap(), media_type="application/xml")

    # For SEO: serve a crawler-complete document for each explicit public route.
    def methodology_shell(path: str) -> HTMLResponse:
        index_html = _frontend_dir() / "index.html"
        if not index_html.is_file():
            raise HTTPException(status_code=404)
        return HTMLResponse(_methodology_html(index_html, path))

    # For SEO: close over each path so a query string cannot alter its
    # canonical metadata.
    def methodology_endpoint(path: str) -> Callable[[], HTMLResponse]:
        def endpoint() -> HTMLResponse:
            return methodology_shell(path)

        return endpoint

    for path in _METHODOLOGY_PATHS:
        app.add_api_route(path, methodology_endpoint(path),
                          include_in_schema=False)
    app.add_api_route("/robots.txt", robots, include_in_schema=False)
    app.add_api_route("/sitemap.xml", sitemap, include_in_schema=False)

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
