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
