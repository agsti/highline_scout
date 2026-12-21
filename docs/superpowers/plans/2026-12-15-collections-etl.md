# Collections ETL Implementation Plan

> Use the executing-plans skill when implementation is requested. Steps use checkboxes for tracking.

Build one exposure collection per precomputed region. Each collection contains an ordered list of scouting zones, a center, a name, and a cover image field. The collections ETL publishes a SQLite snapshot. The enrichment ETL uses the existing GeoNames and Wikimedia Commons logic and caches its output separately.

## Proposed defaults

- Use `(kind, region)` as the collection identity within a country and `exposure` as the first kind.
- Use the top-ranked zone's center in WGS84 longitude and latitude order. For an empty region, use the center of the grid bounds.
- Name each collection after its region. Use the first available attributed image in zone order as its cover. Allow a missing image when enrichment has no match or runs in names-only mode.
- Publish regional collections only. Regenerate the new databases from existing candidate parquet and keep the old snapshots on disk during rollout.

## Build collections

- [ ] Create `highliner/etls/collections/` with `__main__.py` for the CLI, `registry.py` for the supported kinds, `exposure.py` for the existing ranking logic, and `snapshot.py` for SQLite publication. Register the exposure builder in one place. Have each registered builder take a region directory and return a collection with its ordered zones and metadata.
- [ ] Move region loading, pair deduplication, clustering, zone IDs, and serialization from `highliner/etls/ranking.py`. Preserve spans strictly over 70 m and up to 300 m, descending maximum exposure, deterministic ties, and the 1 km polygon spacing rule.
- [ ] Publish `data/<country>/collections.sqlite3` by atomic replacement. Store metadata in `collection` keyed by `(kind, region)` and zone membership in `collection_zone` keyed by `(kind, region, position)`. Keep zone IDs and GeoJSON available to enrichment. Include empty regions as collections with no members.
- [ ] Update `tests/test_ranking_etl.py` for the collection schema. Assert that two regions produce exactly two exposure collections, each preserves the old regional order and spacing, and an empty collection has a center and no members. Verify a failed rebuild leaves the prior snapshot readable.

## Enrich collections

- [ ] Rename `highliner/etls/ranking_enrich.py` to `highliner/etls/collections_enrich.py`. Dispatch through the same collection registry, using an optional enrichment handler for each kind. Register the existing name and photo lookup flow for exposure.
- [ ] Read the source snapshot in one transaction. Reuse GeoNames matching, the shared Commons photo cache, the existing retry behavior, and the default photo limit of 20 per list. Keep `--gazetteer` and `--photo-limit 0`. Preserve existing cached place-photo rows when introducing the renamed database.
- [ ] Write `data/<country>/collections-enrichment.sqlite3` with zone enrichment and a collection cover keyed by collection identity. Pick the first zone in collection order with an available image and retain its source, creator, and license. Associate covers with the input snapshot so a rebuild cannot attach an old cover to a changed collection.
- [ ] Update `tests/test_ranking_enrich.py`. Assert that the first available image becomes the cover, attribution survives, a repeated run reuses cached lookups, and an empty collection or a collection without a photo yields a null cover. Check that the CLI reports a missing collections snapshot before fetching GeoNames.

## Wire commands and verify

- [ ] Rename the `justfile` recipes to `just etl-collections <country>` and `just etl-collections-enrich <country>`. Replace the ranking ETL section in `README.md` with both commands, database paths, and metadata rules. Enrichment runs as a separate command after the build.
- [ ] Rename the ranking test files to reflect collections and run the focused tests, `just check`, and `just test`. Run both commands against a temporary fixture data root with a local gazetteer and `--photo-limit 0`. Query the databases to confirm the new names, regional collection metadata, and ordered zone membership.
