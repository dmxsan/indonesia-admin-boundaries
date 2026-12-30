# Indonesia Administrative Boundaries

<p align="center"><strong>English 🇬🇧</strong> | <a href="README.id.md">Bahasa Indonesia 🇮🇩</a></p>

Clean, reproducible GeoJSON and GeoPackage boundaries of Indonesia across all five administrative levels — from **national** down to **subdistricts (*kecamatan*)** and **villages (*desa/kelurahan*)** — derived from official **Badan Informasi Geospasial (BIG)** data (**June 2026 / *Edisi Tahun 2026 Semester 1*** — `38` provinces, `514` districts, `7,432` subdistrict source records, and `84,503` village source records / `83,536` coded in processed web tiers).

- **Interactive Map & Code Inspector:** Browse all 4 administrative layers (provinces, districts, kecamatan, desa/kelurahan) live on [**XLab Boundary Explorer**](https://lab.dmxsan.dev/indo-boundaries/).
- **Direct-Fetch Mirror (`04`-`05`) & GeoParquet 1.1 Suite:** Unzipped per-district GeoJSONs for subdistricts and villages, the canonical 10-file GeoParquet 1.1 suite (`geoparquet/*-v2026.06.parquet`), and the village postcode table (`data/village-postcodes-v2026.06.parquet`) are mirrored on [**Hugging Face**](https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries) for direct HTTPS and DuckDB queries without cloning release ZIPs.

---

## Resolution Tiers & Visual Comparison

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/tier_comparison_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/tier_comparison.svg">
  <img alt="Indonesia Administrative Boundaries — Resolution Tier Comparison" src="assets/tier_comparison.svg">
</picture>

Boundaries are distributed across **three resolution tiers** and **two GitHub channels** so web maps stay fast and lightweight while full-resolution GIS workflows retain complete precision:

| Tier | Simplification | Distribution | Contents & Sizes | Best for |
| --- | --- | --- | --- | --- |
| **1. Official Unsimplified** | `0°` (cleaned coverage, full source resolution) | [**GitHub Release `v2026.06`**](https://github.com/dmxsan/indonesia-admin-boundaries/releases/tag/v2026.06) | Levels `01`–`05` merged & split packs (`518 MiB – 1.5 GiB`) | QGIS, PostGIS, DuckDB, exact area calculations, sub-meter small-island coastlines |
| **2. High-Detail** | `2e-05°` (~2.2 m, 6 decimal places) | Git `main` ([`processed-data/high-detail/`](processed-data/high-detail)) for `02`–`03`; Release `v2026.06` ZIP (`~634 MiB`) + [Hugging Face](https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries) for `04`–`05` | 590 Git GeoJSONs (`<= 14.09 MB` each) + 1,040 subdistrict/village files in release ZIP & HF | Regional, district, subdistrict & village maps, direct URL fetch, zoomed-in satellite overlays |
| **3. Simplified** | `0.001°` (~111 m, 6 decimal places) | Git `main` ([`processed-data/simplified/`](processed-data/simplified)) for `01`–`03`; Release `v2026.06` ZIP (`~454 MiB`) for `04`–`05` | 3 nationwide Git files (`6.3` / `7.4` / `13 MB`) + 1,040 subdistrict/village files in release ZIP | Fast nationwide choropleths & browser maps showing all provinces, districts, or local subdivisions |

> All `simplified/` and `high-detail/` polygons are processed together with `shapely.coverage_clean`, `coverage_simplify`, and `coverage_union_all` — guaranteeing **zero overlapping shared borders** and **zero artificial interior sliver gaps**.

---

## Repository Structure

```text
processed-data/
├── simplified/                            # 0.001° (~111 m) — nationwide merged
│   ├── 01-national/indonesia.geojson
│   ├── 02-provinces/indonesia_provinces.geojson
│   └── 03-districts/indonesia_districts.geojson
└── high-detail/                           # 2e-05° (~2.2 m) — split by region
    ├── 02-provinces/
    │   ├── province-only/                 # 38 files (1 per province)
    │   └── with-districts/                # 38 files (districts per province)
    └── 03-districts/                      # 514 files (1 per kabupaten/kota)
metadata/source.json                       # Source provenance & topology checks
metadata/catalog.json                      # Machine-readable index of 38 provinces & 514 districts
notebooks/explore_boundaries.ipynb         # Interactive 3-tier comparison map
scripts/
├── geoparquet.py                          # Export canonical 10-file GeoParquet 1.1 suite & manifest
├── ingest.py                              # Download, clean & build all tiers (levels 01-05)
├── lower_levels.py                        # BIG MapServer download, coverage build & packaging for 04-05
└── validate.py                            # Geometry, topology, metadata, release & GeoParquet checks
CITATION.cff                               # Citation metadata (repo & BIG source)
```

---

## Quick Usage (Direct Fetch, Pinned to `v2026.06`)

Fetch any file in `processed-data/` directly via `raw.githubusercontent.com` without cloning the repository:

> **Tip (Tracking the latest edition):** These examples pin `/v2026.06/` so your projects stay locked to the immutable June 2026 edition. Replace `/v2026.06/` with `/main/` if you always want the latest release.

### Python (`geopandas`)

```python
import geopandas as gpd

BASE = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data"

# Fast nationwide map (0.001° simplified)
provinces = gpd.read_file(f"{BASE}/simplified/02-provinces/indonesia_provinces.geojson")

# Zoomed regional districts (2e-05° high-detail)
jateng_districts = gpd.read_file(f"{BASE}/high-detail/02-provinces/with-districts/Jawa_Tengah.geojson")
```

### JavaScript (`fetch`)

```javascript
const BASE = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data";

// All 514 districts for nationwide choropleth (~13 MB)
const districtsRes = await fetch(`${BASE}/simplified/03-districts/indonesia_districts.geojson`);
const indonesiaDistricts = await districtsRes.json();

// Single high-detail kabupaten/kota
const soloRes = await fetch(`${BASE}/high-detail/03-districts/Kota_Surakarta.geojson`);
const soloGeoJSON = await soloRes.json();
```

To inspect and compare tiers interactively in Jupyter, open [notebooks/explore_boundaries.ipynb](notebooks/explore_boundaries.ipynb). For programmatic lookup by official Kemendagri/BPS code, bounding box, or file path across all `38` provinces and `514` districts, fetch [`metadata/catalog.json`](metadata/catalog.json).

### GIS & Cloud Workflows (QGIS, GEE & DuckDB)

- **QGIS Desktop (No Download):** Load any `raw.githubusercontent.com/.../v2026.06/processed-data/.../*.geojson` URL via *Layer → Data Source Manager → Vector → Protocol: HTTP(S), cloud, etc.*. To stream a single Official (`0°`) region — including subdistricts or villages — directly from GitHub Release `v2026.06` without downloading the full archive, choose *Source Type: File* (so QGIS doesn't prepend a second `/vsicurl/`) and paste:
  ```text
  /vsizip//vsicurl/https://github.com/dmxsan/indonesia-admin-boundaries/releases/download/v2026.06/official_03-districts_split-by-district.zip/03-districts/Kota_Surakarta.geojson
  /vsizip//vsicurl/https://github.com/dmxsan/indonesia-admin-boundaries/releases/download/v2026.06/official_05-villages_split-by-district.zip/05-villages/Jawa_Tengah/Kota_Surakarta.geojson
  ```
- **Google Earth Engine (Python API):** Load a district or province High-Detail GeoJSON (`≲ 8 MB` on disk to stay safely under GEE's `10 MiB` serialized HTTP payload limit) straight into `ee.FeatureCollection(requests.get(url).json())` without uploading a Table asset:
  ```python
  import ee, requests

  ee.Initialize(project="your-gcp-project")
  url = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data/high-detail/02-provinces/with-districts/Jawa_Tengah.geojson"
  roi = ee.FeatureCollection(requests.get(url).json())
  ```
- **DuckDB Spatial (GeoParquet 1.1 & GeoJSON over HTTPS):** Query the Hugging Face GeoParquet 1.1 files directly using row-group pruning on `bbox` and attribute columns (the geometry column is named `geometry`):
  ```sql
  INSTALL httpfs;
  LOAD httpfs;
  INSTALL spatial;
  LOAD spatial;

  -- Pruned spatial + attribute query against 84,502 high-detail villages
  SELECT WADMPR, WADMKK, WADMKC, WADMKD, KDEPUM, postcode, geometry
  FROM read_parquet('https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries/resolve/main/geoparquet/05-villages-high-detail-v2026.06.parquet')
  WHERE bbox.xmax >= 110.78
    AND bbox.xmin <= 110.86
    AND bbox.ymax >= -7.60
    AND bbox.ymin <= -7.53;

  -- Or query by postcode without downloading all 29 row groups
  SELECT WADMPR, WADMKK, WADMKC, WADMKD, KDEPUM, postcode, geometry
  FROM read_parquet('https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries/resolve/main/geoparquet/05-villages-high-detail-v2026.06.parquet')
  WHERE postcode = '57561';
  ```

### Canonical 10-File GeoParquet 1.1 Suite (`v2026.06`)

All 10 GeoParquet 1.1 files use `ZSTD` compression, 2D `EPSG:4326` `WKB` geometries in the `geometry` column, a GeoParquet 1.1 `bbox` covering struct (`xmin`, `ymin`, `xmax`, `ymax`), administrative-code sorting, and multi-row-group chunking on levels `03`-`05`. Levels `02`-`05` include non-null `WADMPR`, and level `05` includes left-joined `postcode` and `postcode_source` columns from `indonesia-kodepos`.

| File (`geoparquet/...`) | Level | Tier | Rows | Row Groups | Size |
| --- | --- | --- | --- | --- | --- |
| `01-national-simplified-v2026.06.parquet` | `01` | `simplified` | `1` | `1` | `3.82 MiB` |
| `01-national-official-v2026.06.parquet` | `01` | `official` | `1` | `1` | `585.15 MiB` |
| `02-provinces-simplified-v2026.06.parquet` | `02` | `simplified` | `38` | `1` | `4.54 MiB` |
| `02-provinces-high-detail-v2026.06.parquet` | `02` | `high-detail` | `38` | `1` | `92.50 MiB` |
| `02-provinces-official-v2026.06.parquet` | `02` | `official` | `38` | `1` | `594.84 MiB` |
| `03-districts-simplified-v2026.06.parquet` | `03` | `simplified` | `514` | `5` | `7.18 MiB` |
| `03-districts-high-detail-v2026.06.parquet` | `03` | `high-detail` | `514` | `5` | `116.80 MiB` |
| `03-districts-official-v2026.06.parquet` | `03` | `official` | `514` | `5` | `640.07 MiB` |
| `04-subdistricts-high-detail-v2026.06.parquet` | `04` | `high-detail` | `7,285` | `8` | `552.52 MiB` |
| `05-villages-high-detail-v2026.06.parquet` | `05` | `high-detail` | `84,502` | `29` | `741.06 MiB` |

---

## Official & Lower-Level Releases (`v2026.06`)

Because BIG's full-resolution nationwide GeoJSONs and lower-level (`04-subdistricts` & `05-villages`) packs exceed GitHub's `100 MB` Git file limit, they are published as clean, unified release assets on [**GitHub Release `v2026.06`**](https://github.com/dmxsan/indonesia-admin-boundaries/releases/tag/v2026.06) (all strictly `< 2 GiB` per file).

### 1. All-in-One GeoPackage *(Levels 01–03 — Recommended for QGIS, Python, DuckDB & PostGIS)*

| Asset | Contents | Size |
| --- | --- | --- |
| `official_all-levels_indonesia.gpkg.zip` | Single GeoPackage with merged `country`, `provinces`, and `districts` layers and SQLite spatial index | `~1.5 GiB` |

### 2. Full-Resolution Merged GeoJSONs *(1 single nationwide file per level)*

| Asset | Contents | Size |
| --- | --- | --- |
| `official_01-national_indonesia_merged.geojson.gz` | Indonesia national outline (`1` feature) | `~518 MiB` |
| `official_02-provinces_merged.geojson.gz` | All `38` provinces merged into one GeoJSON | `~527 MiB` |
| `official_03-districts_merged.geojson.gz` | All `514` districts merged into one GeoJSON | `~567 MiB` |
| `official_04-subdistricts_merged.geojson.gz` | All `7,432` subdistrict (*kecamatan*) source records | `~761 MiB` |
| `official_05-villages_merged.geojson.gz` | All `84,503` village (*desa/kelurahan*) source records | `~1.1 GiB` |

### 3. Full-Resolution Split Archives *(individual human-readable `.geojson` files inside `.zip`)*

| Asset | Contents | Size |
| --- | --- | --- |
| `official_02-provinces_split-by-province.zip` | `38` files (`02-provinces/province-only/<Province>.geojson`) | `~527 MiB` |
| `official_02-provinces_split-with-districts.zip` | `38` files (`02-provinces/with-districts/<Province>.geojson`) | `~567 MiB` |
| `official_03-districts_split-by-district.zip` | `514` files (`03-districts/<District>.geojson`) | `~567 MiB` |
| `official_04-subdistricts_split-by-district.zip` | Split by district (`04-subdistricts/<Province>/<District>.geojson`) | `~710 MiB` |
| `official_05-villages_split-by-district.zip` | Split by district (`05-villages/<Province>/<District>.geojson`) | `~1.03 GiB` |

### 4. Web-Ready Processed Tiers *(Levels 04–05)* & Release Metadata

| Asset | Contents | Size |
| --- | --- | --- |
| `high-detail_04-subdistricts_05-villages.zip` | `2e-05°` tier (`04-subdistricts/<Province>/<District>.geojson` & `05-villages/<Province>/<District>.geojson`) | `~634 MiB` |
| `simplified_04-subdistricts_05-villages.zip` | `0.001°` tier (same folder structure) | `~454 MiB` |
| `catalog.json` | Unified lookup mapping Kemendagri codes, province/district names, and archive member paths across all 5 levels | `~852 KiB` |
| `metadata_validation-reports.zip` | Source manifest and regional geometry/coverage validation reports | `~487 KiB` |
| `SHA256SUMS.txt` | Release-wide SHA-256 checksums for all 15 assets above | `~1.6 KiB` |

### Reading & Verifying Release Assets

You can verify downloaded archives against `SHA256SUMS.txt` (attached to the release) and read individual regions from the split archives in Python without unpacking the entire zip:

```bash
# Verify downloaded release files
sha256sum -c SHA256SUMS.txt
```

```python
import geopandas as gpd

# Read one official unsimplified district straight from the split zip
seribu = gpd.read_file(
    "zip://official_03-districts_split-by-district.zip!03-districts/Administrasi_Kepulauan_Seribu.geojson"
)

# Read all official villages (desa/kelurahan) for one district without unpacking the full archive
solo_villages = gpd.read_file(
    "zip://official_05-villages_split-by-district.zip!05-villages/Jawa_Tengah/Kota_Surakarta.geojson"
)

# Or query by bounding box from the GeoPackage
bbox_df = gpd.read_file(
    "zip://official_all-levels_indonesia.gpkg.zip",
    layer="districts",
    bbox=(106.56, -5.78, 106.64, -5.72),
)
```

---

## Attribute Schema & Data Notes

### Properties Included

| Property | Level | Description |
| --- | --- | --- |
| `WADMPR` | Province & below | Official province name |
| `WADMKK` | District & below | Official kabupaten/kota name |
| `WADMKC` | Subdistrict & Village | Official kecamatan name *(levels 04–05)* |
| `WADMKD` | Village | Official desa/kelurahan name *(level 05)* |
| `KDPPUM` | Province & below | Ministry of Home Affairs (Kemendagri / PUM) province code |
| `KDPKAB` | District & below | Kemendagri / PUM kabupaten/kota code |
| `KDCPUM` | Subdistrict & Village | Kemendagri / PUM kecamatan code *(levels 04–05)* |
| `KDEPUM` | Village | Kemendagri / PUM desa/kelurahan code *(level 05)* |
| `KDPBPS` | Province & District | BPS province code *(nullable in BIG 2026 source)* |
| `KDBBPS` | District | BPS kabupaten/kota code *(nullable in BIG 2026 source)* |
| `name`, `iso_a2`, `iso_a3` | Country (`indonesia.geojson`) | `Indonesia`, `ID`, `IDN` |

The companion [indonesia-kodepos repository](https://github.com/dmxsan/indonesia-kodepos) ([Release `v2026.12`](https://github.com/dmxsan/indonesia-kodepos/releases/tag/v2026.12)) keeps the postcode lookup and its audit. Join it to the village layer from `v2026.06` using `KDEPUM`, or search postcodes live on [XLab Boundary Explorer](https://lab.dmxsan.dev/indo-boundaries/).

### Dataset Notes (`v2026.06` vs. `v2023.09` Baseline)

- **Exact 2026 counts and village reconciliation:** **`38` provinces**, **`514` kabupaten/kota**, **`7,432` subdistrict source records** (`7,285` in the high-detail GeoParquet), and **`84,503` village source records**. In levels `01`-`03`, `21` non-district water/maritime polygons with null `WADMKK` are excluded and logged in [`metadata/source.json`](metadata/source.json). For level `05`, `84,503` raw BIG village records reconcile to `84,502` valid high-detail polygons (`OBJECTID 18254` sliver removed), `83,536` coded polygons (`966` uncoded polygons keep null `KDEPUM`), and `83,529` unique `KDEPUM` codes (`7` duplicate `KDEPUM` polygons are preserved during the many-to-one `indonesia-kodepos` join, where `3` relocated entries have null `postcode`). In levels `04`-`05`, unallocated/uncoded BIG polygons remain stored under `<Province>/_unassigned*.geojson`.
- **2026 official naming updates from BIG:** Reflects current official names (e.g., `Daerah_Khusus_Ibukota_Jakarta`, `Administrasi_Kepulauan_Seribu`, `Kota_Administrasi_Jakarta_*`, `Kota_Padangsidimpuan`, `Kota_Tanjungbalai`, `Mukomuko`, `Toli-Toli`), and eliminates earlier `None.geojson` / merged-name artifacts. The untouched 2023 dataset remains preserved under Git tag `v2023.09`.
- **Duplicate district names:** If two provinces share a district name, files in `high-detail/03-districts/` are automatically disambiguated as `<WADMKK>__<WADMPR>.geojson`.
- **RFC 7946 compliant:** 2D WGS84 (`EPSG:4326`) coordinates, counter-clockwise exterior rings, valid geometries, and coverage validation recorded in [`metadata/source.json`](metadata/source.json).

---

## Reproducing Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Download BIG archive + ISO metadata XML into raw-data/ and build processed-data/ + dist/ (levels 01–03)
python scripts/ingest.py --download

# (Optional: include BIG MapServer levels 04-subdistricts and 05-villages into dist/)
python scripts/ingest.py --download --include-lower-levels

# (Optional: build only levels 04–05 using existing metadata/catalog.json)
python scripts/ingest.py --download --lower-levels-only

# (Optional: skip building dist/ release archives if you only need processed-data/)
python scripts/ingest.py --download --skip-dist

# 2. Validate all 593 GeoJSON files, topological coverage, and metadata parity
python scripts/validate.py

# (Optional: also validate level 04-05 release archives and SHA256SUMS.txt in dist/)
python scripts/validate.py --lower-levels-dist dist

# 3. Build and validate the canonical 10-file GeoParquet 1.1 suite into dist/geoparquet/
python scripts/geoparquet.py --output-dir dist/geoparquet --kodepos-csv ../indonesia-kodepos/data/kodepos.csv
python scripts/validate.py --geoparquet-dir dist/geoparquet --require-all-geoparquet
```

---

## Data Source, Attribution & License

- **Provider:** Badan Informasi Geospasial (BIG) — [Ina-Geoportal](https://tanahair.indonesia.go.id/) & [Geoportal BIG](https://geoportal.big.go.id/)
- **Source Dataset:** `BATAS_KABKOTA_AR_2026` (*Edisi Tahun 2026 Semester 1*, revised `2026-06-12`, metadata ID `TASWIL5000020260612KABKOTA`)
- **Dual License:** See [`LICENSE`](LICENSE) — scripts in `scripts/` are **MIT-licensed**; geospatial data remains **© Badan Informasi Geospasial (BIG)** and requires mandatory attribution to BIG (commercial resale of raw BIG data is restricted; see `LICENSE` for details).
- **Citation:** Structured citation metadata for both this repository and BIG's source dataset is available in [`CITATION.cff`](CITATION.cff).

> *"Data batas yang berstatus indikatif tidak dapat dijadikan referensi hukum."*  
> (Indicative boundary data cannot be used as a legal reference.)

## Verify the boundary export

Use a Python environment with the packages in `requirements.txt`. Run from the repository root.

```sh
python -m unittest discover -s tests -p test_pipeline.py -k end_to_end_synthetic -k rejects_overlapping
```

The tests build temporary GeoJSON files for two provinces and four districts. Validation must preserve the lake and reject overlapping polygons. Expect two passing tests. Inspect the validator output and failing assertion for count or topology errors.
