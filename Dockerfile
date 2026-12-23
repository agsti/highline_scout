# Frontend build stage: compile the Vite/React app into static assets.
FROM node:20-bookworm-slim AS frontend

WORKDIR /app/frontend

# Install deps against the lockfile first so a source-only change doesn't
# re-resolve the whole tree.
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci

COPY frontend/ ./
# Shared localized URL slugs live in the Python package; the frontend stage
# only copies frontend/, so import the canonical JSON from the repo layout.
COPY highliner/core/localized_slugs.json /app/highliner/core/localized_slugs.json
ARG VITE_GEOAPIFY_API_KEY
RUN npm run build

# Build stage: resolve dependencies into a venv using uv + the locked versions.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Only the deps are needed here; the project itself is run from source (below),
# so we skip installing it and avoid a rebuild on every source change.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

# --- ETL/command runner -------------------------------------------------
FROM python:3.12-slim-bookworm AS runner

WORKDIR /app

# unar and 7z are both needed and neither substitutes for the other: Chile's
# RAR sidecars use a compression method 7z cannot read, while Ireland's GSI
# LiDAR ships .7z archives that unar does not handle. p7zip-full is the package
# that provides /usr/bin/7z; plain p7zip only gives 7zr.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl git unar p7zip-full \
    && curl --proto '=https' --tlsv1.2 -sSf https://just.systems/install.sh \
        | bash -s -- --to /usr/local/bin \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY highliner ./highliner
COPY justfile pyproject.toml ./
COPY scripts/runner/entrypoint.sh /app/entrypoint.sh

RUN /app/.venv/bin/python -m highliner.etls.chunk.ocean

ENV PATH="/app/.venv/bin:$PATH" \
    UV_CACHE_DIR=/app/.cache/uv \
    PYTHONUNBUFFERED=1

# The ocean prebuild above populates /app/cache as root, and the platform runs
# the job as an arbitrary non-root UID, so that tree has to be group/other
# writable too — otherwise a country ETL cannot create its cache/<country>/.
RUN mkdir -p /artifacts /app/.cache/uv /app/cache \
    && chmod -R a+rwX /app/.venv /app/cache \
    && chmod 0777 /app /artifacts /app/.cache /app/.cache/uv /app/cache

ENTRYPOINT ["/app/entrypoint.sh"]

# Runtime stage: just the venv + source, no uv or build cache.
FROM python:3.12-slim-bookworm

WORKDIR /app

# rasterio's bundled native libs (GDAL et al.) link against libexpat, which the
# slim image omits — without it `import rasterio` fails with a missing
# libexpat.so.1 at startup.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

# Run as a non-root user. UID/GID 1000 matches the owner of the mounted data/
# volume on the host (/mnt/data/highliner, owned by 1000:1000), so the server
# reads partitions as owner rather than relying on world-readable file bits.
# The server is read-only at runtime (reads parquet, sends feedback email — no
# writes to /app), so no path in the image needs to be writable by it.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app

COPY --from=builder /app/.venv /app/.venv
COPY highliner ./highliner
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Run from source so highliner.server.app.create_app() finds the frontend build
# at /app/frontend/dist (resolved relative to the package: parent.parent.parent
# of highliner/server/app.py, then frontend/dist).
#
# WEB_CONCURRENCY sets uvicorn's worker count (it reads the env var natively).
# Handlers are sync `def`, so blocking parquet reads already run in Starlette's
# threadpool without stalling the event loop; workers buy CPU parallelism across
# cores past the GIL. Each worker holds its own process-wide partition LRU
# (PARTITION_CACHE_MAXSIZE), so memory scales ~linearly with worker count —
# keep this modest and override per-host from the deploy (vps repo) rather than
# baking a large default here.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    WEB_CONCURRENCY=2

# Drop privileges: everything above needs no elevated rights, and the copied
# files are world-readable, so the app user can import from source and the venv.
USER app

EXPOSE 8000

# --proxy-headers + --forwarded-allow-ips: the container is only reachable via
# Traefik, so trust its X-Forwarded-* headers to recover the real client scheme
# and IP (used by slow_request telemetry and request logging). "*" is safe here
# because nothing but the proxy can reach the container on the docker network.
CMD ["uvicorn", "highliner.server.app:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
