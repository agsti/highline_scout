# Rolling out Discover collections by country

The shared ETL builds **Exposure** and **Rivers** collections for the 17 countries and territories with precomputed scouting data. Each country publishes a separate SQLite database. Use the [Spain runbook](spain-collections-runbook.md) for a worked example of the inputs, ranking, enrichment, and verification.

## Exposure rollout

Use one country database per rollout. Start with France as a pilot. The local checkout already has its GeoNames country code and three protected-area layers.

1. Check that the country’s intended regions have `grid.json` and `pairs/q_*.parquet`. The builder discovers every region with a grid, including legacy or empty entries. Check the expected region IDs before publishing.
2. Check the country’s protected-area inputs in `data/<country>/restrictions/`. The builder uses parquet files whose IDs are registered in `highliner/core/restrictions.py`. Missing layers produce incomplete overlap coverage. Confirm that the local layer set is the one intended for publication, and refresh it through the country’s restriction ETL when needed.
3. For nearby names and photos, supply the ISO 3166-1 alpha-2 code in `data/<country>/country_code` or pass a local GeoNames dump using `--gazetteer PATH`. Use the gazetteer option if this rollout should leave the country’s IP-based automatic selection configuration as it is. Set `data/<country>/<region>/display_name` where the region’s directory ID needs a better display label.
4. Build and enrich. Omitting `--in-place` allows the first build to create the SQLite database.

   ```sh
   country=france
   just etl-collections "$country" --only exposure
   just etl-collections-enrich "$country"
   ```

5. Check the database at `data/<country>/collections.sqlite3`. Expect one Exposure collection per intended grid. Investigate unexpectedly empty collections, check for current enrichment and photo credits, and verify one region’s unfiltered list and restriction-filtered list through the API. In the exclusion request, use the country’s actual layer IDs.

   ```sh
   curl -fsS 'http://localhost:8000/collections?country=france'
   ```

6. Publish the verified SQLite snapshot to the corresponding country directory of the serving data root. Confirm the production API and Discover UI show it for the intended country. Repeat for the next country using the same build and verification steps.

### Local rollout inventory

The counts below reflect intended local grids with at least one candidate partition. The Netherlands has a backup grid alongside its canonical `netherlands` region. Build from a separate data root containing only the canonical region if the backup is present. The GeoNames codes are the values to use when enabling default enrichment. France, Italy, and the United Kingdom already have a local `country_code` file.

| Country directory | Regions | GeoNames code |
| --- | ---: | --- |
| `austria` | 9 | AT |
| `canada` | 13 | CA |
| `chile` | 17 | CL |
| `czechia` | 1 | CZ |
| `france` | 13 | FR |
| `french_polynesia` | 3 | PF |
| `ireland` | 1 | IE |
| `italy` | 20 | IT |
| `luxembourg` | 1 | LU |
| `malta` | 1 | MT |
| `netherlands` | 1 | NL |
| `poland` | 1 | PL |
| `slovenia` | 1 | SI |
| `switzerland` | 1 | CH |
| `united_kingdom` | 4 | GB |
| `united_states` | 51 | US |

## Rivers rollout

The Rivers ETL uses these country adapters to prepare river centerlines. It caches downloaded or normalized inputs under `data/<country>/rivers/`.

| Source | Countries and territories |
| --- | --- |
| BEV GGN INSPIRE Watercourse | Austria |
| BCN Red Hidrográfica | Chile |
| IGN and OFB BD TOPAGE 2026 | France |
| DAF BD TOPO Hydrographie | French Polynesia |
| Official Cours d’eau GeoPackage | Luxembourg |
| GUGiK BDOT10k rivers and streams | Poland |
| MITECO Tramos de ríos | Spain |
| OS Open Rivers and DAERA River Segments | United Kingdom |
| Overture Maps Water regional extracts | Canada, Czechia, Ireland, Italy, Malta, Netherlands, Slovenia, Switzerland, and United States |

The source candidates and their licenses are listed in the [river dataset inventory](river-datasets.md). The Overture adapters query a pinned release by grid bounds and retain river and stream lines. Spain requires the MITECO archive at the path specified in its runbook. Other registered adapters prepare their inputs as part of the build.

All countries use the JRC surface-water occurrence and 2024 seasonality products. Austria, Czechia, France, Ireland, Italy, Luxembourg, Malta, Netherlands, Poland, Slovenia, and Spain also use classified freshwater bathing sites from the EEA 2025 service. For the other countries, a qualifying surface-water observation supplies the evidence. A regional Rivers collection can be empty when none of its mapped spans satisfies the evidence rules. Wide scouting grids load JRC raster windows on demand.

Use the default build to publish both collection kinds together. It clusters the shared spans once per region.

```sh
country=france
just etl-collections "$country"
just etl-collections-enrich "$country"
```

For an existing database, use `just etl-collections "$country" --only rivers --in-place` when refreshing only Rivers, then rerun enrichment. Supply a local GeoNames dump via `--gazetteer PATH` if the country has no configured code. Names-only enrichment requires `--photo-limit 0` and clears any existing cover records. A normal enrichment can be retried if Wikimedia Commons throttles image requests.

Compare the SQLite collection counts to the intended grid count, check for current enrichment and run `PRAGMA quick_check`. In a Rivers collection with entries, verify a sample API result has river-source credit, a measured distance within 100 m, and either bathing-site details or qualifying observed water. Check that the stored water and river geometries display in Discover when present. Verify the previously published Exposure collections after a targeted Rivers rebuild.
