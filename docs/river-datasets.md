# River datasets for scouting collections

Inventory checked on 15 December 2026. It covers the 17 countries and territories with precomputed regions in the local data index. Download sizes refer to the packages named in the table. Some include other hydrography or topographic layers. Feature counts are shown where a bulk size could not be verified.

| Country or territory | Dataset and coverage | Size and access | Reuse and caveats |
|---|---|---|---|
| Austria | **GGN INSPIRE Watercourse**, national river and stream network | **61 MB** zipped File Geodatabase. GML also available. | CC BY 4.0. [Official catalog](https://geoportal.inspire.gv.at/metadatensuche/srv/api/records/0b709690-bcfb-43da-9324-31e4bb4f4250) |
| Canada | **National Hydro Network**, nationwide. The newer **Canadian Hydrospatial Network** is rolling out by work unit. | **15 GB** surface hydrography bundle with watercourse lines, or **28.7 GB** for the linear flow network. Both are zipped GeoPackages. | Open Government Licence–Canada. [NHN catalog](https://open.canada.ca/data/en/dataset/a4b190fe-e090-4e6d-881e-b87956c07977) · [Download sizes](https://www.download-telecharger.services.geo.ca/pub/nrcan_rncan/vector/geobase_nhn_rhn/gpkg_en/CA/) · [Newer network](https://open.canada.ca/data/dataset/ae385105-e48c-4b54-bd0f-dfb7303301cb) |
| Chile | **BCN Red Hidrográfica**, national drainage lines | **48 MB** zipped Shapefile | Free use with BCN attribution. The publisher describes the geometry as reference-grade. [BCN downloads](https://www.bcn.cl/siit/mapas_vectoriales/) |
| Czechia | **ČÚZK INSPIRE Physical Waters**, national 1:10,000 watercourse lines and other hydrography | **454 MB** zipped GeoPackage. WFS also available. | CC BY 4.0. [Official metadata](https://geoportal.gov.cz/php/micka/record/basic/CZ-CUZK-HY-V) · [Download](https://openzu.cuzk.gov.cz/opendata/HY-P/HY-P.zip) |
| France | **BD TOPAGE 2026 Cours d’eau**, metropolitan France including Corsica | **200 MB** watercourse-only GeoPackage ZIP | Licence Ouverte 2.0. [Official catalog](https://www.data.gouv.fr/datasets/cours-deau-metropole-2026-bd-topage-r) |
| French Polynesia | **DAF BD TOPO Hydrographie**, with river lines in the territorial topographic database | **280 MB** for the full File Geodatabase | Licence Ouverte 2.0. The archive includes other topographic layers. [Tefenua catalog](https://tefenua-polynesie.opendata.arcgis.com/datasets/4b278e71fb25414a80e4b8d425d05b7a) · [File metadata](https://www.arcgis.com/sharing/rest/content/items/4b278e71fb25414a80e4b8d425d05b7a?f=json) |
| Ireland | **EPA/Ordnance Survey River Network Routes**, Republic of Ireland at 1:50,000 | **102,108 routes** in the feature service. Shapefile available. Bulk size unverified. | CC BY 4.0. Small streams and drains are represented selectively. [Official catalog](https://data.gov.ie/en_GB/dataset/river-network-routes) · [EPA downloads](https://gis.epa.ie/GetData/Download) |
| Italy | **IGM DBSN Elemento Idrico**, national hydrographic lines | **2.39 million line features** via WFS. File Geodatabases by province. River-only bulk size unverified. | ODbL 1.0. The layer includes artificial and underground features that can be filtered. [IGM catalog](https://igmi.esercito.difesa.it/servizi/database-di-sintesi-nazionale/) · [Feature count](https://igmi.esercito.difesa.it/porta-magna/wfs/dbsn-simplex?service=WFS&version=2.0.0&request=GetFeature&typeNames=dbsn%3Ael_idr&resultType=hits) |
| Luxembourg | **Cours d’eau**, national surface watercourses | **7.6 MB** GeoPackage | CC0. [Official download](https://data.public.lu/en/datasets/cours-deau/) |
| Malta | **Planning Authority INSPIRE Watercourse**, monitored watercourses | WFS. Bulk size unverified. | CC BY 4.0. The basin plan identifies three designated temporary watercourses. [WFS resource and license](https://portal.data.gov.mt/en_GB/dataset/watercourse/resource/b72820b3-8153-4516-9298-f41498514338) · [Basin management plan](https://energywateragency.gov.mt/wp-content/uploads/2026/07/3rd-RBMP-MASTER-DOCUMENT.pdf#page=93) |
| Netherlands | **Kadaster TOP10NL**, water lines and polygons for the European Netherlands | Water-only feature API. Full topography is **2.87 GB** zipped GML or **11.31 GB** GeoPackage. | CC BY 4.0. The water layers include canals and other water features. [Feature API](https://api.pdok.nl/kadaster/brt-top10nl/ogc/v1?f=html) · [Bulk download sizes](https://service.pdok.nl/brt/topnl/atom/top10nl.xml) |
| Poland | **GUGiK BDOT10k rivers and streams**, national 1:10,000 coverage | **201 MB** GeoParquet or **546 MB** GeoPackage for the river and stream layer | Free for any purpose. [Official catalog](https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/) · [GeoParquet](https://opendata.geoportal.gov.pl/bdot10k/schemat2021/GeoParquet/OT_SWRS_L.parquet) |
| Slovenia | **DRSV Hidrografija**, national surface-water lines | **170 MB** zipped Shapefile. GeoJSON-capable feature service also available. | CC BY 4.0. The ZIP host had a certificate mismatch during verification. [Official catalog](https://podatki.gov.si/dataset/hidrografija1) · [Feature service](https://geohub.gov.si/ags/rest/services/DRSV/Hidrografija/MapServer/4202) |
| Spain | **MITECO Tramos de ríos**, national 1:25,000 river segments. IGN IGR Hidrografía v1 is a higher-detail option. | **416 MB** zipped Shapefile. Ten of the full IGN v1 basin packages alone total **6.1 GB**. | MITECO permits free use with attribution. The 416 MB layer dates to 2017. [MITECO downloads](https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/red-hidrografica.html) · [IGN catalog](https://centrodedescargas.cnig.es/CentroDescargas/hidrografia) |
| Switzerland | **swisstopo swissTLM3D watercourses**, Switzerland and Liechtenstein | **4.8 GB** for the full topographic GeoPackage ZIP | Reuse with source credit. The watercourse layer includes intermittent and underground channels. [Product and downloads](https://www.swisstopo.admin.ch/en/landscape-model-swisstlm3d) · [Reuse terms](https://www.swisstopo.admin.ch/en/terms-of-use-free-geodata-and-geoservices) |
| United Kingdom | **OS Open Rivers** for Great Britain plus **DAERA River Segments** for Northern Ireland | **46 MB** combined Shapefile ZIPs, about 39 MB for Great Britain and 8 MB for Northern Ireland | Open Government Licence. Great Britain’s lines are generalized, which matters for exact crossings. [OS sizes](https://docs.os.uk/os-downloads/products/water-portfolio/os-open-rivers/os-open-rivers-overview/coverage-and-file-sizes) · [DAERA downloads](https://www.daera-ni.gov.uk/publications/rivers-digital-datasets) |
| United States | **USGS 3D Hydrography Program**, staged annual vectors for the contiguous US and Alaska. Legacy **NHD** covers Hawaii and territories. | **13.7 GB** combined zipped File Geodatabases, or **25.3 GB** as GeoPackages, for the contiguous US and Alaska | Public domain. The staged release combines new elevation-derived features with legacy mapping. [3DHP downloads](https://www.usgs.gov/3d-hydrography-program/access-3dhp-data-products) · [Legacy downloads](https://www.usgs.gov/national-hydrography/access-national-hydrography-products) |

For a river collection, measure the distance from each highline candidate line to a mapped river or stream and record intersections. Where the source identifies canals, underground sections, or intermittent channels, those attributes can determine which watercourses qualify. The offline build can use the source geometry and publish the resulting matches and distances.

## Hydro-only extracts

[Overture Maps Water](https://docs.overturemaps.org/schema/reference/base/water/) offers a common source across the inventory. Select water features by scout-region bounds, retain line geometries classified as river or stream, and write only the required fields to GeoParquet. The source also carries names and intermittent-flow flags where available. OpenStreetMap coverage varies by region. [Source and license](https://docs.overturemaps.org/guides/base/) · [Bounding-box access](https://docs.overturemaps.org/getting-data/cloud-sources/)

A sample export from one 0.15° × 0.11° window per country or territory returned river or stream lines in all 17 windows. The compressed GeoParquet files were 22–395 KB each with only feature ID, class, and geometry. These sizes describe sample windows and do not estimate the full scouting footprint.

For an official-source build, the following options avoid the largest packages in the table.

| Area | Smaller source or download |
|---|---|
| Canada | Download the NHN work-unit packages that overlap the scouting areas and keep their watercourse lines. [Work-unit downloads and index](https://open.canada.ca/data/en/dataset/a4b190fe-e090-4e6d-881e-b87956c07977) |
| French Polynesia | Query the DAF river-line layer by bounding box. The service reports **31,195 lines** across the territory and supports GeoJSON. [River-line service](https://services.arcgis.com/L4H4rU26VyhEF588/ArcGIS/rest/services/Rivi%C3%A8re_cours_eau_BD_TOPO_Hydrographie/FeatureServer/12) |
| Netherlands | Query the TOP10NL water-line collection by area. [Feature API](https://api.pdok.nl/kadaster/brt-top10nl/ogc/v1?f=html) |
| Switzerland | FOEN’s **63.5 MB** national stream-order Shapefile ZIP is based on the older VECTOR25 network. [FOEN water geodata](https://www.bafu.admin.ch/de/wasser-geodaten) · [Dataset details](https://www.bafu.admin.ch/de/geodaten-wasser) |
| United States | Request just the USGS 3DHP flowlines within each area. Check coverage against legacy NHD where needed. [USGS flowline query documentation](https://doi-usgs.github.io/hydrogeofetch/reference/get_3dhp.html) |

## Measured river and stream extracts

The 17 samples total **2.32 MB**. Each file contains only feature ID, class, and line geometry. These windows show what a small extract looks like. The size of an extract for all scouting areas depends on their extent and waterway density.

| Country or territory | Window center (latitude, longitude) | Line features | Compressed GeoParquet |
| --- | --- | ---: | ---: |
| Austria | 47.270, 11.390 | 457 | 130.6 KB |
| Canada | 51.180, -115.570 | 129 | 86.9 KB |
| Chile | -38.770, -72.960 | 5 | 35.1 KB |
| Czechia | 50.090, 14.420 | 417 | 93.3 KB |
| France | 44.560, 6.090 | 264 | 128.2 KB |
| French Polynesia | -17.610, -149.430 | 134 | 259.7 KB |
| Ireland | 53.010, -6.350 | 317 | 175.1 KB |
| Italy | 45.920, 10.910 | 291 | 72.2 KB |
| Luxembourg | 49.610, 6.120 | 480 | 147.7 KB |
| Malta | 35.880, 14.350 | 25 | 22.0 KB |
| Netherlands | 51.840, 5.850 | 56 | 25.2 KB |
| Poland | 49.300, 19.980 | 1,103 | 394.6 KB |
| Slovenia | 46.340, 13.550 | 91 | 67.0 KB |
| Spain | 42.035, 1.225 | 158 | 265.6 KB |
| Switzerland | 46.590, 7.860 | 553 | 224.8 KB |
| United Kingdom | 56.000, -3.920 | 193 | 72.8 KB |
| United States | 37.740, -119.550 | 105 | 116.9 KB |
