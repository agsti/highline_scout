# Highliner Finder

Find potential highline zones in Catalonia from ICGC LIDAR terrain.

A highline is a slackline rigged between two cliff anchors and suspended in the
air across a gap. This tool scans terrain elevation data for **zones** —
clusters of nearby cliff-rim points where at least two anchors face each other
across a deep gap at a riggable distance. Each zone reports its highline
height range: per pair, the lower anchor's elevation minus the lowest terrain
point between the anchors.

## How it works

1. **Precompute** (offline) — tile a region's bbox into chunks; for each chunk,
   download ICGC bare-earth DTM (5 m, EPSG:25831), compute slope, find cliff-rim
   **anchor points** with their **directional sectors** (where the ground drops
   away), and pair facing anchors across a gap (directional gate + exposure
   check) at a loose envelope. Anchors and candidate pairs are stored sparsely
   as GeoParquet partitions; the raw DTM is discarded once a chunk is processed
   — nothing raster-shaped persists on disk.
2. **Serve** — a FastAPI + Leaflet map reads the precomputed pairs in the
   current viewport, narrows them with adjustable sliders (length, height
   difference, exposure), clusters the survivors, and draws potential **zones**
   colored by highline height.

## Setup

This project uses [`uv`](https://docs.astral.sh/uv/). The geospatial stack
(rasterio, geopandas, pyproj, …) needs a Python with available wheels; a managed
3.12 works well:

    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -e ".[dev]"

(Plain `python -m venv` also works if your interpreter has matching wheels.)

## Use

    # 1. precompute anchors + candidate pairs for Spain (8 workers)
    just etl-chunk spain 8
    # 2. serve the map
    .venv/bin/highliner-server
    # open http://127.0.0.1:8000/

Tune extraction/pairing defaults in `highliner/core/config.py`.

### Place search

Set `VITE_GEOAPIFY_API_KEY` in `frontend/.env.local` and restart Vite to
enable place autocomplete locally. In production, set the same variable in
the app container's environment. The server supplies it to the browser at
runtime. A GitHub Actions repository variable or Docker build argument of the
same name can also supply a build-time fallback. Restrict the browser key in
Geoapify to the allowed website origins. Without a key, the control is hidden.

## Protected-area overlays

The map can overlay Catalan protected-area boundaries (Natura 2000 ZEC/ZEPA,
PEIN, Parcs Naturals, Reserves de Fauna) so you can see whether a potential
zone falls in a restricted area. Download them once from the Generalitat WFS:

    just etl-restriction spain   # -> data/spain/restrictions/<layer>.parquet

Then toggle the layers from the **Restrictions** panel on the map. They are
informational only — being outside a drawn area does not imply rigging is
allowed. Always confirm access and permissions on the ground.

## Scouting-zone collections

Run the collections ETL after updating a country's candidate partitions.

    just etl-collections spain

It publishes `data/spain/collections.sqlite3` in a transaction, with one exposure
collection per region. Each collection has a title in Catalan, Spanish, and English and uses the top
zone's center. An empty collection uses the center of the region's grid bounds. Zones
are ordered by peak modeled exposure for spans over 70 m and up to 300 m, with
at least 1 km between selected zone boundaries. The `collection` table is keyed
by `(kind, region)` and `collection_zone` stores the zones in position order.
The build records intersecting protected-area layer IDs for each zone from the
country’s precomputed restriction layers. Rebuild collections after updating those layers.
New kinds are registered in `highliner/etls/collections/registry.py`.

For Spain’s river collections, download MITECO’s
[Tramos de ríos archive](https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=riospfafs.zip)
and place it at `data/spain/rivers/riospfafs.zip`. Run `just etl-collections spain`
to publish one `rivers` collection per region alongside the exposure collections.
Use `just etl-collections spain --only rivers` to build and replace only river
collections. Existing exposure collections and their current enrichment stay
available. Add `--in-place` to require an existing SQLite database and update it
transactionally. Use `--only exposure` to rebuild only exposure collections.
The river build runs when the archive is present. It keeps zones with at least
one candidate span within 100 m of a mapped river line. The collection orders
zones by stable zone ID and keeps selected footprints at least 1 km apart.
A span intersecting a river line has distance
zero. Zone properties include `river_distance_m`, `intersects_river`,
`river_name` (when named by MITECO), and `river_source`. The build uses the
available river linework as supplied. Each newly built river zone includes
`zone.properties.related_features`, a WGS84 GeoJSON FeatureCollection. Discover
draws matching river linework clipped to the selected zone footprint plus 10 m.
Rebuild the river collections to refresh the overlays in an existing snapshot.
The ETL checks each river zone’s full footprint against Spain’s precomputed
ENP, ZEC, and ZEPA layers. In collection view, Informative mode shows overlap
badges and offers layer choices in the Restrictions panel. Exclude mode omits
zones that intersect an enabled layer. Switch modes from the map menu.
Run `just etl-restriction spain` to build or refresh those layers before
rebuilding collections.

Fuente: Ministerio para la Transición Ecológica y el Reto Demográfico.

After building collections, run enrichment for nearby names and cover images.

    just etl-collections-enrich spain
    just etl-collections-enrich spain --photo-limit 0  # names only

Enrichment uses a cached GeoNames country dump or a local dump passed with
`--gazetteer`. It prefers nearby named terrain within 3 km and falls back to
a settlement when available. It checks Wikimedia Commons for reusable photos
for the first 20 zones in each collection by default. River covers use credited
photos of named gorges or canyons matched within 3 km of a zone. Zones that
match the same place share lookups, and misses are retried after seven days.

Both commands use `data/spain/collections.sqlite3`. Enrichment exposes
`zone_enrichment` by zone ID and `collection_cover` by kind and region. Each
API request borrows one read-only connection from a per-process pool. The pool
opens connections on demand and retains at most eight idle connections across
countries. Each request starts a fresh read transaction. The API serves enrichment when
`enriched_snapshot.snapshot_id` matches `snapshot.snapshot_id`. If an older
`collections-enrichment.sqlite3` exists, the next ETL run imports its cached
enrichment into the shared database and leaves the old file on disk.
A collection uses the first
available photo in zone order as its cover. An empty collection, a collection
without an available image, or a names-only run has a null cover. Photos depict
nearby places. Display each photo's source and license alongside it, and
credit [GeoNames](https://www.geonames.org/) for names.

Rebuilding identical collections keeps the same snapshot ID. Enrichment reuses
zone-to-place matches when the GeoNames dump and zone centers match the cache,
and discards matches for removed zones. Wikimedia photos are cached by place
across builds, including unsuccessful searches for seven days.

Discover uses localized country, collection, and region names in collection links:

- Catalan `/ca/mapa/espanya/colleccions/mes-exposats/catalunya`
- Spanish `/es/mapa/espana/colecciones/mas-expuestos/cataluna`
- English `/en/map/spain/collections/most-exposed/catalonia`

Selecting a zone appends its stable ID. A link opens in the language selected
by its path. Switching languages updates the URL in place, keeping the
collection and zone. Older links starting with `/map/` still open in the
visitor's active language. A zone link centers the map on that zone, including
when it is outside the first page or excluded by protected-area filters.

`GET /collections?country=spain` lists collection summaries with localized titles in the `names` object.
`GET /collections/exposure/<region>?country=spain&limit=20` returns the summary
and the first page of zones in collection order. Pass the returned
`next_cursor` as `cursor` to continue scrolling. A null cursor marks the final
page. Pass comma-separated protected-area layer IDs in `exclude_in_restriction`
to omit intersecting zones before pagination. If the collections change
mid-scroll, the endpoint responds with HTTP 409 and the client can restart from
the first page. Covers and zone enrichment are included when they match the
current snapshot.

## Tests

    .venv/bin/python -m pytest

Browser tests use Playwright and Chromium (Node 20+). Install once:

    just install-web
    cd frontend && npx playwright install chromium

Run against the committed mini dataset; FastAPI and Vite start automatically:

    just test-e2e

Check every country on a running local app or production deployment:

    E2E_BASE_URL=http://127.0.0.1:5173 just test-e2e
    E2E_BASE_URL=https://YOUR_PRODUCTION_HOST just test-e2e

With `E2E_BASE_URL`, no servers start and only the all-country smoke test runs.
It discovers countries from `/countries`, verifies nonempty density cells render,
and clicks populated hotspots until candidate line zones render with
positive pair counts. It uses the default length/exposure filters and informative
restriction mode, so protected areas do not hide terrain candidates. Every
advertised country must have data; empty countries fail rather than being skipped.
This checks one populated area per country, not every region or partition.

Add `--headed` to watch Chromium. Country failures are collected so the remaining
countries still run. Screenshots are attached for each country's density and zones;
failures retain traces in `frontend/test-results/`. View the HTML report with
`cd frontend && npx playwright show-report`.

The **Production browser smoke test** GitHub Actions workflow runs daily at
06:17 UTC against `https://highlinescout.com`. It also supports **Run workflow**
with an optional `base_url` input. Set the repository Actions variable
`E2E_BASE_URL` to change the scheduled target. Each run uploads the Playwright
report and screenshots (plus traces on failure), retained for 14 days. The
schedule becomes active once the workflow is on the default branch.

## Caveat

Results are **zones to scout**, not confirmed-riggable lines. Terrain data
cannot reveal bolts, trees, loose rock, access, or permissions. Scout responsibly.
