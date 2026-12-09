---
name: highline-zone-report
description: Use when someone wants a standalone HTML map of ranked Highliner Finder scouting zones, with local terrain names and sourced photos of the area.
---

# Highline zone report

Build the report in the Highliner Finder checkout. Use the user's country, region partitions, length limits, zone count, and minimum separation. For an unspecified count and spacing, use five zones with 1 km between polygon boundaries. Keep an upper length limit only when the request or the preceding report specifies one. Rank by modeled peak exposure.

## Rank before researching

Run the zone extractor with the repo environment. Use the indexed region directory names. List each overlapping partition that belongs in the search as a separate positional argument.

```bash
PYTHONPATH=. .venv/bin/python .claude/skills/highline-zone-report/scripts/rank.py \
  --min-length 70 --max-length 300 --spacing 1000 \
  --output /tmp/highline-zones.json \
  data/spain/catalonia data/spain/catalonia2 data/spain/catalunya
```

The script uses the app's seam deduplication and 50 m anchor clustering in a common metric CRS. It greedily takes the highest remaining zone with sufficient edge-to-edge separation. A minimum length is exclusive. A supplied maximum length is inclusive. Use the report's zone coordinates for research. If fewer zones qualify, show the available results and retain the requested spacing. For border areas, check whether a name or photo is across the administrative boundary and describe it accurately.

## Research each area

Create a JSON array with one object per ranked zone, in order. Use the zone coordinates to search official topographic maps or gazetteers, land managers, and geographically identified image archives such as Wikimedia Commons. Prefer the local name of a nearby cliff, gorge, peak, or ridge and link to a source that places it nearby. The named feature is a landmark near the zone. Use an exact cliff name for the zone only if the source locates it there. Use a sourced nearby town or a coordinate label if a terrain feature remains unverified.

Find an online photo for each zone where available. Open the original photo page. Check its caption or coordinates against the zone, and verify that the specific photo permits the intended reuse. Download a modest JPEG, PNG, or WebP when reuse permits embedding. Include creator, original page, license name, and a license link. If the photo can only be linked, set `source` and omit `file`. Explain whether it shows the zone, a nearby feature, or the wider area. Leave the photo absent when the location or reuse terms cannot be verified.

Each object accepts `feature`, `feature_url`, and `photo`. A photo accepts `file` relative to the enrichment JSON, `alt`, `caption`, `creator`, `source`, `license`, and `license_url`. Keep source links and specific credits in the HTML.

## Render and verify

```bash
.venv/bin/python .claude/skills/highline-zone-report/scripts/render.py \
  /tmp/highline-zones.json /tmp/zone-context.json catalonia-highlines.html \
  --title "Catalonia’s highest scouting zones"
```

For geographic context, pass `--boundary` with a simplified GeoJSON geometry or Feature and `--boundary-source` with its source URL. Pass `--relief` with a JSON object containing Leaflet `bounds` and a local raster `file`. Pass `--relief-source` with its source and credit URL. Select a lawful terrain source such as public elevation data rendered as shaded relief. Place optional context labels with `--places`, a JSON array of objects with `name`, `lat`, and `lon`. Include provincial capitals and nearby towns or terrain features where useful.

The report bundles Leaflet from the existing frontend dependencies, inline zone polygons, and eligible local photos. Verify the saved file in a browser with networking disabled. Check that the selected zone count, map polygons, zoom controls, and photos render and that each zone's feature and photo credits can be read. Define exposure as the lower anchor elevation above the lowest modeled surface sampled beneath an eligible span. Label these results as scouting zones. Keep measured or documented highline heights distinct from modeled terrain exposure when adding comparisons.

## Deliver the report

Return the generated HTML’s absolute filepath in the final response every time. Make it a clickable local file link and include the full path in a code span so it is easy to copy. Use the actual output location from this run.
