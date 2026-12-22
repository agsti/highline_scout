# Rebuilding Spain’s Discover collections

Spain publishes two collections per scouting region in Discover. **Exposure** ranks zones by peak modeled exposure. **Rivers** ranks river-adjacent zones using nearby classified bathing sites and observed surface water. Both use the existing terrain candidate partitions and publish to the same country database at `data/spain/collections.sqlite3`.

For other countries, see the [country rollout guide](collections-rollout.md).

## Inputs

| Input | Location and preparation |
| --- | --- |
| Python environment | From the repo root, use `uv venv --python 3.12 .venv` and `uv pip install --python .venv/bin/python -e ".[dev]"` if the environment is missing. The commands below use the repository’s `just` recipes. |
| Candidate spans | Each intended region needs `data/spain/<region>/grid.json` and its precomputed `pairs/q_*.parquet`. If starting without candidate data, run `just etl-chunk spain 8`. Rebuilding with existing partitions requires no fresh terrain download or density build. |
| Protected areas | Reuse `data/spain/restrictions/{enp,zec,zepa}.parquet` or run `just etl-restriction spain` to prepare or refresh the MITECO layers. The build records footprint overlaps for the layers available, so check that all three files are present before a publish that needs complete exclusion coverage. |
| Mapped rivers | Download MITECO’s national river-segment archive to `data/spain/rivers/riospfafs.zip` and leave it zipped. The Spain builder skips Rivers if the archive is missing. [MITECO river segments ZIP](https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=riospfafs.zip) |
| Classified bathing sites | The Rivers builder fetches the EEA 2025 Spain data if `data/spain/rivers/bathing-water-2025.geojson` is missing. It keeps classified river and lake sites rated Excellent, Good, or Sufficient. [EEA 2025 service](https://marine.discomap.eea.europa.eu/arcgis/rest/services/BathingWater/BathingWater_Dyna_WM_2025/MapServer) |
| Observed surface water | The Rivers builder fetches the JRC Global Surface Water v1.5 2024 occurrence and seasonality tiles for the regional grids and caches them under `data/spain/rivers/surface-water/`. Keep the cached files for repeat builds. [JRC data downloads](https://global-surface-water.appspot.com/download) |
| Names and photos | Enrichment uses a cached Spain GeoNames dump, or `--gazetteer PATH` for a local ZIP or text file, and Wikimedia Commons for credited photos. Make network access available when required inputs or lookups are uncached. |

The ETL discovers every direct child of `data/spain/` with a `grid.json`. The published set consists of `andalucia`, `aragon`, `asturias`, `canarias`, `cantabria`, `castilla_la_mancha`, `castilla_y_leon`, `catalonia`, `ceuta`, `comunitat_valenciana`, `extremadura`, `galicia`, `illes_balears`, `la_rioja`, `madrid`, `melilla`, `murcia`, `navarra`, and `pais_vasco`. If legacy `catalonia2` or `catalunya` grids are present, use a separate data root containing only the intended regions. Both collections commands take `--data-dir PATH`, where `PATH` is the parent of the `spain/` directory.

## Build and enrich

Run from the repository root. Download the river archive once if it is missing, then build and enrich in sequence.

```sh
mkdir -p data/spain/rivers
curl --fail --location --retry 3 \
  'https://gis.miteco.gob.es/descargas/app/DescargaFichero?f=riospfafs.zip' \
  --output data/spain/rivers/riospfafs.zip
unzip -t data/spain/rivers/riospfafs.zip

just etl-collections spain
just etl-collections-enrich spain
```

For a targeted refresh of an existing database, use one of the following build commands, then run enrichment. A changed single-kind build replaces that kind’s rows and clears its covers for regeneration. Run the jobs sequentially so enrichment uses the published snapshot.

```sh
just etl-collections spain --only rivers --in-place
just etl-collections spain --only exposure --in-place
```

A full build stages the rankings and publishes them transactionally. A changed full snapshot needs enrichment to serve the new snapshot’s names and covers. Enrichment reuses cached place and image matches and defaults to 20 zones per collection for photo lookup. Use `--photo-limit 0` for names only or raise the limit to search deeper. River covers prefer credited Commons images associated with local watercourses. Discover uses its fallback illustration when no cover is available.

## Rules behind the results

Both builders deduplicate and cluster precomputed spans over 70 m and up to 300 m. Both apply 1 km minimum spacing between selected zone footprints and store overlaps with ENP, ZEC, and ZEPA as metadata.

- **Exposure** sorts by descending peak modeled exposure and breaks ties by stable zone ID. The list API returns up to 100 eligible zones per region after applying exclusions. The ETL retains lower-ranked zones needed to fill that limit for each restriction-layer combination. The map can include the retained backfill.
- **Rivers** requires at least one candidate span within 100 m of a mapped MITECO river, including crossings. It also requires either a classified inland bathing site within 750 m of a zone anchor or a qualifying JRC pixel within 250 m of the closest point on the matched river and within 50 m of the mapped reach. Pixels need at least 60% occurrence and at least eight months of water in the 2024 seasonality product. Zones with classified bathing sites come first. Within each group, the score favors shorter distances and lower modeled terrain relief. The surface-water group also favors more persistent water. Stable zone IDs break final ties. Zone details can include river, bathing-site and water-observation evidence. River lines shown on the map are clipped to 10 m beyond the zone footprint, so a proximity match can have no visible river segment.

The collections identify scouting leads. The measurements describe modeled terrain and published water observations. They provide no field confirmation of riggability, approach access, or current bathing conditions.

## Verify the result

1. Open `data/spain/collections.sqlite3` read-only and check the regional coverage, saved entries, and enrichment snapshot. With the published grids, expect 19 collections per kind. Entry and cover totals can change with inputs and photo availability.

   ```sh
   sqlite3 -readonly data/spain/collections.sqlite3 <<'SQL'
   PRAGMA quick_check;
   SELECT kind, COUNT(*) AS regions FROM collection GROUP BY kind;
   SELECT kind, COUNT(*) AS saved_zones FROM collection_zone GROUP BY kind;
   SELECT c.kind, COUNT(*) AS current_covers
   FROM collection_cover AS c JOIN snapshot AS s USING (snapshot_id)
   GROUP BY c.kind;
   SELECT EXISTS (
     SELECT 1 FROM enriched_snapshot JOIN snapshot USING (snapshot_id)
   ) AS enriched;
   SQL
   ```

2. With the API running via `just dev`, check the summaries, a filtered Exposure page, and Rivers details. The detail response’s `next_cursor` can be passed as `cursor` to verify pagination.

   ```sh
   curl -fsS 'http://localhost:8000/collections?country=spain'
   curl -fsS 'http://localhost:8000/collections/exposure/catalonia?country=spain&exclude_in_restriction=enp,zec,zepa&limit=5'
   curl -fsS 'http://localhost:8000/collections/rivers/catalonia?country=spain&limit=5'
   ```

3. Open Spain in Discover and inspect one collection of each kind. Check that selecting a zone highlights its saved shape, that enabling a protected-area exclusion removes intersecting entries, and that available covers show attribution. For Rivers, check that a zone with stored water evidence displays its details and related map features.

For code changes, run the focused backend tests.

```sh
uv run pytest tests/test_collections_etl.py tests/test_collections_enrich.py \
  tests/highliner/server/router/test_collections.py
```

The SQLite database and source caches are gitignored. A code deployment alone does not publish a rebuilt database. Verify the collections endpoint in the environment where the snapshot is served.

## References

- [Earlier collections ETL plan](superpowers/plans/2026-12-15-collections-etl.md)
- [River dataset inventory](river-datasets.md)
- [Exposure builder](../highliner/etls/collections/exposure.py) and [Rivers builder](../highliner/etls/collections/rivers.py)
