# Ranking ETL Implementation Plan

**Goal** Precompute country and per-region highline rankings for indexed reads.

**Architecture** Cluster eligible pairs within each terrain partition's region using the existing zone service. Reuse those zones for country rankings, with the same greedy spacing filter. Publish a complete SQLite snapshot by atomic replacement.

**Tech stack** Python, Shapely, PyProj, SQLite.

- [x] Verify a small parquet fixture produces ranked, spaced country and region snapshots.
- [x] Add the ETL CLI and expose it through the Justfile.
- [x] Verify the snapshot can be paged by rank and rebuilt deterministically.
