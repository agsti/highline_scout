"""Server-rendered semantic HTML for public crawler-facing routes."""

from __future__ import annotations

import json
import sqlite3
from html import escape
from pathlib import Path
from typing import Any, TypedDict

from fastapi import FastAPI

from highliner.core.collections import COLLECTIONS_DB
from highliner.core.localized_slugs import LANGS, collection_path, map_path
from highliner.server import seo
from highliner.server.repositories.collections import CollectionConnectionPool
from highliner.server.seo_pages import format_place_id

_ROOT = '<div id="root"></div>'
_JS_HIDE = (
    '<script>document.documentElement.classList.add("js")</script>'
    "<style>.js .ssr-fallback{display:none!important}</style>"
)
_FALLBACK_STYLE = (
    "position:absolute;width:1px;height:1px;padding:0;margin:-1px;"
    "overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0"
)
_HOME_INTRO = (
    "Highline Scout finds potential highline spots to scout from public "
    "terrain data. Results are zones to review in person, not verified lines."
)
_MAP_INTRO = (
    "Explore potential highline scouting zones in {name}. "
    "Open a ranked collection or switch to another country map."
)
_COLLECTION_INTRO = {
    "ca": "{name}. Resum de zones candidates per explorar.",
    "es": "{name}. Resumen de zonas candidatas para explorar.",
    "en": "{name}. Summary of candidate zones to scout.",
}
_BREADCRUMB_HOME = {"ca": "Inici", "es": "Inicio", "en": "Home"}
_COUNTRIES_LABEL = {"ca": "Mapes per país", "es": "Mapas por país",
                    "en": "Country maps"}
_COLLECTIONS_LABEL = {
    "ca": "Col·leccions", "es": "Colecciones", "en": "Collections",
}
_LANGUAGES_LABEL = {"ca": "Idiomes", "es": "Idiomas", "en": "Languages"}
_HOW_IT_WORKS = {
    "ca": "Com funciona", "es": "Cómo funciona", "en": "How it works",
}
class _MethodologyCopy(TypedDict):
    title: str
    intro: str
    method: str
    stages: tuple[str, str, str]
    data: str
    safety: str
    safety_body: str
    map_link: str


_METHODOLOGY: dict[str, _MethodologyCopy] = {
    "en": {
        "title": "How it works: The smarter way to scout your next line",
        "intro": (
            "Highline Scout points to potential highline spots to scout, "
            "not verified lines."
        ),
        "method": "The process",
        "stages": (
            "We analyse terrain information from public sources to identify "
            "cliff rims and potential gaps.",
            "We group results into zones so you can prioritise where to scout.",
            "Use the map as a starting point, then assess every spot in person.",
        ),
        "data": (
            "Terrain and map data come from public sources and may be "
            "incomplete or out of date."
        ),
        "safety": "Safety and limitations",
        "safety_body": (
            "Anchors, terrain, access, permissions, and suitability need "
            "in-person assessment. Do not assume a result is riggable or safe."
        ),
        "map_link": "Explore the map",
    },
    "ca": {
        "title": (
            "Com funciona: una manera més intel·ligent d'explorar "
            "la teva propera línia"
        ),
        "intro": (
            "Highline Scout assenyala possibles spots de highline per "
            "explorar, no línies verificades."
        ),
        "method": "El procés",
        "stages": (
            "Analitzem informació del terreny de fonts públiques per trobar "
            "vores de cingle i buits potencials.",
            "Agrupem els resultats en zones perquè puguis prioritzar on explorar.",
            "Fes servir el mapa com a punt de partida i valora cada spot "
            "sobre el terreny.",
        ),
        "data": (
            "Les dades de terreny i de mapa provenen de fonts públiques i "
            "poden ser incompletes o estar desactualitzades."
        ),
        "safety": "Seguretat i límits",
        "safety_body": (
            "Els ancoratges, el terreny, l'accés, els permisos i la idoneïtat "
            "s'han de valorar en persona. No assumeixis que un resultat és "
            "equipable o segur."
        ),
        "map_link": "Explora el mapa",
    },
    "es": {
        "title": (
            "Cómo funciona: una forma más inteligente de explorar "
            "tu próxima línea"
        ),
        "intro": (
            "Highline Scout señala posibles spots de highline para explorar, "
            "no líneas verificadas."
        ),
        "method": "El proceso",
        "stages": (
            "Analizamos información del terreno de fuentes públicas para "
            "encontrar bordes de acantilado y huecos potenciales.",
            "Agrupamos los resultados en zonas para que puedas priorizar "
            "dónde explorar.",
            "Usa el mapa como punto de partida y valora cada spot sobre "
            "el terreno.",
        ),
        "data": (
            "Los datos de terreno y mapa proceden de fuentes públicas y "
            "pueden estar incompletos o desactualizados."
        ),
        "safety": "Seguridad y límites",
        "safety_body": (
            "Los anclajes, el terreno, el acceso, los permisos y la idoneidad "
            "deben valorarse en persona. No supongas que un resultado es "
            "montable o seguro."
        ),
        "map_link": "Explora el mapa",
    },
}


def _text(value: str) -> str:
    return escape(value, quote=False)


def _attr(value: str) -> str:
    return escape(value, quote=True)


def _link(path: str, label: str) -> str:
    return f'<a href="{_attr(path)}">{_text(label)}</a>'


def _items(links: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{item}</li>" for item in links) + "</ul>"


def inject_root(document: str, body: str, hide_until_js: bool) -> str:
    if hide_until_js:
        document = document.replace("</head>", f"{_JS_HIDE}</head>", 1)
        body = (
            f'<div class="ssr-fallback" style="{_FALLBACK_STYLE}">{body}</div>'
            "<noscript><p>Enable JavaScript to use the interactive map.</p>"
            "</noscript>"
        )
    if _ROOT not in document:
        return document
    return document.replace(_ROOT, f'<div id="root">{body}</div>', 1)


def _country_label(entry: Any) -> str:
    return str(entry.display_name or format_place_id(entry.id))


def _how_it_works_links() -> str:
    return _items([
        _link(f"/{lang}/how-it-works", _HOW_IT_WORKS[lang]) for lang in LANGS
    ])


def _country_links(app: FastAPI, lang: str = "en") -> str:
    links = [
        _link(map_path(entry.id), _country_label(entry))
        for entry in seo._country_entries(app.state.data_dir)
    ]
    return (
        f"<nav aria-label=\"{_attr(_COUNTRIES_LABEL[lang])}\">"
        f"<h2>{_text(_COUNTRIES_LABEL[lang])}</h2>{_items(links)}</nav>"
    )


def _collection_links(
    app: FastAPI, country: str, lang: str, current: tuple[str, str] | None = None,
) -> list[str]:
    pool: CollectionConnectionPool = app.state.collection_connections
    links: list[str] = []
    for row in seo._collection_rows(app.state.data_dir / country, pool):
        names = seo._names_from_row(row)
        label = names.get(lang) or seo._fallback_collection_name(
            row["kind"], row["region"], lang,
        )
        path = collection_path(lang, country, row["kind"], row["region"])
        item = _link(path, label)
        if current == (row["kind"], row["region"]):
            item = f"<strong>{item}</strong>"
        links.append(item)
    return links


def _all_collection_links(app: FastAPI, lang: str = "en") -> str:
    blocks: list[str] = []
    for entry in seo._country_entries(app.state.data_dir):
        links = _collection_links(app, entry.id, lang)
        if not links:
            continue
        heading = _country_label(entry)
        blocks.append(f"<h3>{_text(heading)}</h3>{_items(links)}")
    if not blocks:
        return ""
    label = _COLLECTIONS_LABEL[lang]
    return (
        f"<nav aria-label=\"{_attr(label)}\"><h2>{_text(label)}</h2>"
        f"{''.join(blocks)}</nav>"
    )


def _language_links(paths: dict[str, str], lang: str) -> str:
    links = [
        _link(paths[code], code.upper()) for code in LANGS
    ]
    label = _LANGUAGES_LABEL[lang]
    return (
        f"<nav aria-label=\"{_attr(label)}\"><h2>{_text(label)}</h2>"
        f"{_items(links)}</nav>"
    )


def _zone_summary(zone_json: str, position: int) -> str:
    try:
        payload = json.loads(zone_json)
    except json.JSONDecodeError:
        payload = {}
    props = payload.get("properties") if isinstance(payload, dict) else {}
    if not isinstance(props, dict):
        props = {}
    height = props.get("height_max")
    label = f"Zone {position}"
    if isinstance(height, (int, float)):
        return f"{label}: {int(round(height))} m"
    return label


def _collection_stats(
    country_dir: Path, pool: CollectionConnectionPool, kind: str, region: str,
) -> tuple[int, list[str]]:
    try:
        with pool.connect(country_dir / COLLECTIONS_DB) as db:
            if db is None:
                return 0, []
            count_row = db.execute(
                "SELECT COUNT(*) FROM collection_zone "
                "WHERE kind = ? AND region = ?",
                (kind, region),
            ).fetchone()
            rows = db.execute(
                "SELECT position, zone FROM collection_zone "
                "WHERE kind = ? AND region = ? ORDER BY position LIMIT 5",
                (kind, region),
            ).fetchall()
    except sqlite3.Error:
        return 0, []
    count = int(count_row[0]) if count_row is not None else 0
    summaries = [
        _zone_summary(str(row["zone"]), int(row["position"])) for row in rows
    ]
    return count, summaries


def home_body(app: FastAPI) -> str:
    countries = seo._country_entries(app.state.data_dir)
    collection_count = sum(
        len(seo._collection_rows(
            app.state.data_dir / entry.id, app.state.collection_connections,
        ))
        for entry in countries
    )
    stats = (
        f"{len(countries)} country maps and {collection_count} ranked "
        "collections are available."
    )
    return (
        "<main>"
        "<h1>Highline Scout</h1>"
        f"<p>{_text(_HOME_INTRO)}</p>"
        f"<p>{_text(stats)}</p>"
        "<nav aria-label=\"How it works\">"
        "<h2>How it works</h2>"
        f"{_how_it_works_links()}</nav>"
        f"{_country_links(app)}"
        f"{_all_collection_links(app)}"
        "</main>"
    )


def _country_display_name(app: FastAPI, country: str) -> str:
    for entry in seo._country_entries(app.state.data_dir):
        if entry.id == country:
            return _country_label(entry)
    return format_place_id(country)


def map_body(app: FastAPI, country: str) -> str:
    name = _country_display_name(app, country)
    rows = seo._collection_rows(
        app.state.data_dir / country, app.state.collection_connections,
    )
    intro = _MAP_INTRO.replace("{name}", name)
    stats = f"{len(rows)} ranked collections are listed for this map."
    crumbs = (
        f"<nav aria-label=\"Breadcrumb\"><ol>"
        f"<li>{_link('/', 'Home')}</li>"
        f"<li>{_text(name)} highline scouting map</li>"
        f"</ol></nav>"
    )
    collection_nav = ""
    links = _collection_links(app, country, "en")
    if links:
        collection_nav = (
            "<nav aria-label=\"Collections\"><h2>Collections</h2>"
            f"{_items(links)}</nav>"
        )
    return (
        "<main>"
        f"{crumbs}"
        f"<h1>{_text(name)} highline scouting map</h1>"
        f"<p>{_text(intro)}</p>"
        f"<p>{_text(stats)}</p>"
        f"{collection_nav}"
        f"{_country_links(app)}"
        "<nav aria-label=\"How it works\"><h2>How it works</h2>"
        f"{_how_it_works_links()}</nav>"
        "</main>"
    )


def collection_body(app: FastAPI, parsed: dict[str, str]) -> str:
    lang = parsed["lang"]
    country = parsed["country"]
    name = seo._collection_label(
        app.state.data_dir, app.state.collection_connections, parsed,
    )
    country_name = _country_display_name(app, country)
    count, zones = _collection_stats(
        app.state.data_dir / country, app.state.collection_connections,
        parsed["kind"], parsed["region"],
    )
    crumbs = (
        "<nav aria-label=\"Breadcrumb\"><ol>"
        f"<li>{_link('/', _BREADCRUMB_HOME[lang])}</li>"
        f"<li>{_link(map_path(country), country_name)}</li>"
        f"<li>{_text(name)}</li>"
        "</ol></nav>"
    )
    zone_html = ""
    if zones:
        zone_html = "<h2>Top zones</h2>" + _items(
            [_text(item) for item in zones]
        )
    sibling_links = _collection_links(
        app, country, lang, (parsed["kind"], parsed["region"]),
    )
    sibling_nav = ""
    if sibling_links:
        sibling_nav = (
            f"<nav aria-label=\"{_attr(_COLLECTIONS_LABEL[lang])}\">"
            f"<h2>{_text(_COLLECTIONS_LABEL[lang])}</h2>"
            f"{_items(sibling_links)}</nav>"
        )
    paths = {
        code: collection_path(
            code, country, parsed["kind"], parsed["region"],
            parsed.get("item_id"),
        )
        for code in LANGS
    }
    stats = f"{count} ranked zones."
    return (
        "<main>"
        f"{crumbs}"
        f"<h1>{_text(name)}</h1>"
        f"<p>{_text(_COLLECTION_INTRO[lang].replace('{name}', name))}</p>"
        f"<p>{_text(stats)}</p>"
        f"{zone_html}"
        f"{sibling_nav}"
        f"{_language_links(paths, lang)}"
        f"{_country_links(app, lang)}"
        f"<p>{_link(f'/{lang}/how-it-works', _HOW_IT_WORKS[lang])}</p>"
        "</main>"
    )


def methodology_body(app: FastAPI, path: str) -> str:
    lang = path.strip("/").split("/", 1)[0]
    copy = _METHODOLOGY[lang]
    stages = "".join(f"<li>{_text(stage)}</li>" for stage in copy["stages"])
    paths = {code: f"/{code}/how-it-works" for code in LANGS}
    return (
        "<main>"
        f"<h1>{_text(copy['title'])}</h1>"
        f"<p>{_text(copy['intro'])}</p>"
        f"<h2>{_text(copy['method'])}</h2>"
        f"<ol>{stages}</ol>"
        f"<p>{_text(copy['data'])}</p>"
        f"<h2>{_text(copy['safety'])}</h2>"
        f"<p>{_text(copy['safety_body'])}</p>"
        f"<p>{_link('/', copy['map_link'])}</p>"
        f"{_language_links(paths, lang)}"
        f"{_country_links(app, lang)}"
        f"{_all_collection_links(app, lang)}"
        "</main>"
    )


def route_body(app: FastAPI, path: str) -> tuple[str, bool] | None:
    if path in ("/", "/index.html"):
        return home_body(app), True
    if path in seo.METHODOLOGY_PATHS:
        return methodology_body(app, path), False
    country = seo.parse_map_path(path)
    if country is not None:
        return map_body(app, country), True
    parsed = seo.parse_collection_path(path)
    if parsed is None:
        return None
    return collection_body(app, parsed), True


def apply_route_body(document: str, app: FastAPI, path: str) -> str:
    rendered = route_body(app, path)
    if rendered is None:
        return document
    body, hide_until_js = rendered
    return inject_root(document, body, hide_until_js)
