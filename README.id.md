# Batas wilayah administrasi Indonesia

<p align="center"><a href="README.md">English 🇬🇧</a> | <strong>Bahasa Indonesia 🇮🇩</strong></p>

Dataset batas wilayah administrasi Indonesia dalam format GeoJSON, GeoPackage, dan GeoParquet. Datanya bersih, siap pakai, dan mencakup seluruh lima tingkat administrasi: nasional, provinsi, kabupaten/kota, kecamatan, hingga desa/kelurahan.

Seluruh batas diolah dari rilis resmi Badan Informasi Geospasial (BIG) edisi Juni 2026 ("Edisi Tahun 2026 Semester 1"). Cakupannya meliputi 38 provinsi, 514 kabupaten/kota, 7.432 rekaman sumber kecamatan, dan 84.503 rekaman sumber desa/kelurahan (83.536 berkode resmi pada tingkat olahan web).

- **Peta Interaktif & Inspektur Kode:** Jelajahi seluruh 4 lapisan wilayah (provinsi, kabupaten/kota, kecamatan, desa/kelurahan) langsung di [**XLab Boundary Explorer**](https://lab.dmxsan.dev/indo-boundaries/).
- **Mirror Akses Langsung (`04`-`05`) & Paket GeoParquet 1.1:** File GeoJSON per kabupaten/kota untuk kecamatan dan desa/kelurahan, paket kanonik 10 file GeoParquet 1.1 (`geoparquet/*-v2026.06.parquet`), serta tabel kode pos desa (`data/village-postcodes-v2026.06.parquet`) tersedia di [**Hugging Face**](https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries) untuk akses HTTPS langsung atau kueri DuckDB tanpa mengunduh arsip `.zip`.

---

## Tingkat detail data dan perbandingan visual

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/tier_comparison_dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/tier_comparison.svg">
  <img alt="Perbandingan tiga tingkat detail batas wilayah administrasi Indonesia" src="assets/tier_comparison.svg">
</picture>

Dataset ini tersedia dalam tiga tingkat detail melalui dua jalur distribusi di GitHub. Pembagian ini menjaga peta web tetap ringan, sementara alur kerja GIS tetap mendapat presisi penuh.

| Tingkat detail | Toleransi simplifikasi | Lokasi unduhan | Isi dan ukuran file | Cocok untuk |
| --- | --- | --- | --- | --- |
| 1. Official (tanpa simplifikasi) | `0°` (resolusi penuh dari sumber BIG, topologi sudah dibersihkan) | [Rilis GitHub v2026.06](https://github.com/dmxsan/indonesia-admin-boundaries/releases/tag/v2026.06) | Paket gabungan & terpisah tingkat `01`–`05` (518 MiB hingga 1,5 GiB) | Analisis di QGIS, PostGIS, dan DuckDB, perhitungan luas presisi, serta pemetaan garis pantai pulau kecil hingga skala submeter |
| 2. High-Detail (detail tinggi) | `2e-05°` (sekitar 2,2 m, 6 angka desimal) | Git `main` ([folder high-detail](processed-data/high-detail)) untuk tingkat `02`–`03`; arsip ZIP Rilis `v2026.06` (~634 MiB) + [Hugging Face](https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries) untuk tingkat `04`–`05` | 590 file GeoJSON di Git (maksimal 14,09 MB per file) + 1.040 file kecamatan/desa di arsip rilis & HF | Peta tingkat provinsi, kabupaten/kota, kecamatan, hingga desa/kelurahan, akses langsung lewat URL, dan *overlay* citra satelit |
| 3. Simplified (ringan untuk web) | `0.001°` (sekitar 111 m, 6 angka desimal) | Git `main` ([folder simplified](processed-data/simplified)) untuk tingkat `01`–`03`; arsip ZIP Rilis `v2026.06` (~454 MiB) untuk tingkat `04`–`05` | 3 file gabungan nasional di Git (6,3 MB, 7,4 MB, dan 13 MB) + 1.040 file kecamatan/desa di arsip rilis | Peta koroplet nasional dan peta web interaktif yang menampilkan banyak wilayah sekaligus |

> Semua poligon di `simplified/` dan `high-detail/` disederhanakan bersamaan memakai `shapely.coverage_clean`, `coverage_simplify`, dan `coverage_union_all`. Garis batas antarwilayah tetap menyatu tanpa tumpang tindih dan tanpa celah sempit antarpoligon.

---

## Struktur repositori

```text
processed-data/
├── simplified/                            # 0.001° (~111 m), digabung untuk seluruh Indonesia
│   ├── 01-national/indonesia.geojson
│   ├── 02-provinces/indonesia_provinces.geojson
│   └── 03-districts/indonesia_districts.geojson
└── high-detail/                           # 2e-05° (~2,2 m), dipecah per wilayah
    ├── 02-provinces/
    │   ├── province-only/                 # 38 file, 1 file per batas provinsi
    │   └── with-districts/                # 38 file, berisi kabupaten/kota di tiap provinsi
    └── 03-districts/                      # 514 file, 1 file per kabupaten/kota
metadata/source.json                       # Informasi sumber data dan hasil validasi topologi
metadata/catalog.json                      # Indeks JSON seluruh 38 provinsi dan 514 kabupaten/kota
notebooks/explore_boundaries.ipynb         # Notebook interaktif untuk membandingkan tiga tingkat detail
scripts/
├── geoparquet.py                          # Script ekspor paket kanonik 10 file GeoParquet 1.1 dan manifest
├── ingest.py                              # Script untuk mengunduh, membersihkan, dan memproses data (tingkat 01-05)
├── lower_levels.py                        # Modul unduh, pembersihan topologi, dan pengemasan tingkat 04-05
└── validate.py                            # Script pengujian geometri, topologi, metadata, arsip rilis, dan GeoParquet
tests/
├── test_geoparquet.py                     # Pengujian ekspor dan validasi GeoParquet
└── test_pipeline.py                       # Pengujian end-to-end sintetis dan deteksi tumpang tindih
CITATION.cff                               # Metadata sitasi repositori dan sumber resmi BIG
```

---

## Cara pakai cepat (akses langsung, terkunci di `v2026.06`)

Kamu bisa memanggil semua file di folder `processed-data/` langsung lewat `raw.githubusercontent.com` tanpa mengunduh atau menyalin repositori ini.

> Tips versi terbaru: contoh di bawah dikunci ke `/v2026.06/` agar proyekmu tetap memakai edisi Juni 2026. Ganti `/v2026.06/` menjadi `/main/` jika ingin selalu mengikuti rilis terbaru.

### Python (`geopandas`)

```python
import geopandas as gpd

BASE = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data"

# Peta nasional ringan agar cepat dimuat (0.001° simplified)
provinces = gpd.read_file(f"{BASE}/simplified/02-provinces/indonesia_provinces.geojson")

# Batas kabupaten/kota dalam satu provinsi dengan detail tinggi (2e-05° high-detail)
jateng_districts = gpd.read_file(f"{BASE}/high-detail/02-provinces/with-districts/Jawa_Tengah.geojson")
```

### JavaScript (`fetch`)

```javascript
const BASE = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data";

// Seluruh 514 kabupaten/kota untuk peta koroplet nasional (sekitar 13 MB)
const districtsRes = await fetch(`${BASE}/simplified/03-districts/indonesia_districts.geojson`);
const indonesiaDistricts = await districtsRes.json();

// Satu kabupaten/kota dengan detail tinggi
const soloRes = await fetch(`${BASE}/high-detail/03-districts/Kota_Surakarta.geojson`);
const soloGeoJSON = await soloRes.json();
```

Untuk membandingkan ketiga tingkat detail secara interaktif di Jupyter, buka [notebook perbandingan tingkat detail](notebooks/explore_boundaries.ipynb). Jika kamu perlu mencari kode Kemendagri, kode BPS, batas koordinat wilayah, atau lokasi file secara terprogram, gunakan [indeks katalog JSON di `metadata/catalog.json`](metadata/catalog.json).

### Alur kerja GIS dan cloud (QGIS, GEE, dan DuckDB)

Kamu bisa memakai data batas wilayah ini langsung di beberapa perangkat GIS dan platform analitik berikut:

- QGIS Desktop tanpa unduh manual: muat URL `raw.githubusercontent.com/.../v2026.06/processed-data/.../*.geojson` lewat menu **Layer → Data Source Manager → Vector → Protocol: HTTP(S), cloud, etc.**. Kamu juga bisa membuka satu wilayah versi resmi (`0°`) — termasuk kecamatan atau desa/kelurahan — langsung dari Rilis GitHub `v2026.06` tanpa mengunduh seluruh arsip `.zip`. Pilih **Source Type: File** agar QGIS tidak menggandakan awalan `/vsicurl/`, lalu tempel jalur ini:
  ```text
  /vsizip//vsicurl/https://github.com/dmxsan/indonesia-admin-boundaries/releases/download/v2026.06/official_03-districts_split-by-district.zip/03-districts/Kota_Surakarta.geojson
  /vsizip//vsicurl/https://github.com/dmxsan/indonesia-admin-boundaries/releases/download/v2026.06/official_05-villages_split-by-district.zip/05-villages/Jawa_Tengah/Kota_Surakarta.geojson
  ```
- Google Earth Engine (Python API): file GeoJSON High-Detail berukuran di bawah 8 MB tetap aman dari batas muatan 10 MiB GEE setelah serialisasi. Kamu bisa memuatnya langsung ke `ee.FeatureCollection(requests.get(url).json())` di memori tanpa mengunggah aset tabel:
  ```python
  import ee, requests

  ee.Initialize(project="your-gcp-project")
  url = "https://raw.githubusercontent.com/dmxsan/indonesia-admin-boundaries/v2026.06/processed-data/high-detail/02-provinces/with-districts/Jawa_Tengah.geojson"
  roi = ee.FeatureCollection(requests.get(url).json())
  ```
- DuckDB Spatial (GeoParquet 1.1 dan GeoJSON lewat HTTPS): jalankan kueri spasial langsung dari Hugging Face dengan pemangkasan *row group* lewat kolom `bbox` dan atribut (kolom geometri bernama `geometry`):
  ```sql
  INSTALL httpfs;
  LOAD httpfs;
  INSTALL spatial;
  LOAD spatial;

  -- Kueri spasial dan atribut terpangkas pada 84.502 desa/kelurahan detail tinggi
  SELECT WADMPR, WADMKK, WADMKC, WADMKD, KDEPUM, postcode, geometry
  FROM read_parquet('https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries/resolve/main/geoparquet/05-villages-high-detail-v2026.06.parquet')
  WHERE bbox.xmax >= 110.78
    AND bbox.xmin <= 110.86
    AND bbox.ymax >= -7.60
    AND bbox.ymin <= -7.53;

  -- Atau cari berdasarkan kode pos tanpa mengunduh seluruh file
  SELECT WADMPR, WADMKK, WADMKC, WADMKD, KDEPUM, postcode, geometry
  FROM read_parquet('https://huggingface.co/datasets/dmxsan/indonesia-admin-boundaries/resolve/main/geoparquet/05-villages-high-detail-v2026.06.parquet')
  WHERE postcode = '57561';
  ```

### Paket Kanonik 10 File GeoParquet 1.1 (`v2026.06`)

Seluruh 10 file GeoParquet 1.1 memakai kompresi `ZSTD`, geometri `WKB` 2D `EPSG:4326` pada kolom `geometry`, struktur *covering* `bbox` (`xmin`, `ymin`, `xmax`, `ymax`), pengurutan berdasarkan kode wilayah Kemendagri, serta pemecahan multi-*row group* untuk tingkat `03`-`05`. Tingkat `02`-`05` selalu menyertakan `WADMPR` terisi penuh, dan tingkat `05` menyertakan hasil *left join* `postcode` serta `postcode_source` dari `indonesia-kodepos`.

| File (`geoparquet/...`) | Tingkat | Detail | Baris | Row Group | Ukuran |
| --- | --- | --- | --- | --- | --- |
| `01-national-simplified-v2026.06.parquet` | `01` | `simplified` | `1` | `1` | `3.82 MiB` |
| `01-national-official-v2026.06.parquet` | `01` | `official` | `1` | `1` | `585.15 MiB` |
| `02-provinces-simplified-v2026.06.parquet` | `02` | `simplified` | `38` | `1` | `4.54 MiB` |
| `02-provinces-high-detail-v2026.06.parquet` | `02` | `high-detail` | `38` | `1` | `92.50 MiB` |
| `02-provinces-official-v2026.06.parquet` | `02` | `official` | `38` | `1` | `594.84 MiB` |
| `03-districts-simplified-v2026.06.parquet` | `03` | `simplified` | `514` | `5` | `7.18 MiB` |
| `03-districts-high-detail-v2026.06.parquet` | `03` | `high-detail` | `514` | `5` | `116.80 MiB` |
| `03-districts-official-v2026.06.parquet` | `03` | `official` | `514` | `5` | `640.07 MiB` |
| `04-subdistricts-high-detail-v2026.06.parquet` | `04` | `high-detail` | `7,285` | `73` | `553.04 MiB` |
| `05-villages-high-detail-v2026.06.parquet` | `05` | `high-detail` | `84,502` | `170` | `742.13 MiB` |

---

## Data resmi dan tingkat kecamatan/desa (`v2026.06`)

File GeoJSON asli BIG untuk seluruh Indonesia dan paket tingkat kecamatan (`04-subdistricts`) serta desa/kelurahan (`05-villages`) melewati batas ukuran file Git di GitHub sebesar 100 MB. Karena itu, seluruh paket tersebut tersedia secara terpadu di [Rilis GitHub v2026.06](https://github.com/dmxsan/indonesia-admin-boundaries/releases/tag/v2026.06) dengan ukuran setiap arsip di bawah 2 GiB.

### 1. Paket lengkap GeoPackage *(Tingkat 01–03)*

Cocok untuk pengguna QGIS, Python, DuckDB, dan PostGIS.

| Nama file | Keterangan | Ukuran |
| --- | --- | --- |
| `official_all-levels_indonesia.gpkg.zip` | Satu file GeoPackage berisi tiga lapisan (`country`, `provinces`, dan `districts`) lengkap dengan indeks spasial SQLite | Sekitar 1,5 GiB |

### 2. GeoJSON gabungan nasional *(resolusi penuh)*

Setiap file berisi seluruh wilayah Indonesia untuk satu tingkat administrasi.

| Nama file | Keterangan | Ukuran |
| --- | --- | --- |
| `official_01-national_indonesia_merged.geojson.gz` | Batas luar wilayah nasional Indonesia (1 fitur) | Sekitar 518 MiB |
| `official_02-provinces_merged.geojson.gz` | Seluruh 38 provinsi dalam satu file GeoJSON | Sekitar 527 MiB |
| `official_03-districts_merged.geojson.gz` | Seluruh 514 kabupaten/kota dalam satu file GeoJSON | Sekitar 567 MiB |
| `official_04-subdistricts_merged.geojson.gz` | Seluruh 7.432 rekaman sumber kecamatan | Sekitar 761 MiB |
| `official_05-villages_merged.geojson.gz` | Seluruh 84.503 rekaman sumber desa/kelurahan | Sekitar 1,1 GiB |

### 3. GeoJSON terpisah per wilayah *(resolusi penuh)*

Setiap arsip `.zip` memuat file `.geojson` terpisah per wilayah yang dinamai menurut provinsi dan kabupaten/kota.

| Nama file | Keterangan | Ukuran |
| --- | --- | --- |
| `official_02-provinces_split-by-province.zip` | 38 file terpisah (`02-provinces/province-only/<Province>.geojson`) | Sekitar 527 MiB |
| `official_02-provinces_split-with-districts.zip` | 38 file terpisah (`02-provinces/with-districts/<Province>.geojson`) | Sekitar 567 MiB |
| `official_03-districts_split-by-district.zip` | 514 file terpisah (`03-districts/<District>.geojson`) | Sekitar 567 MiB |
| `official_04-subdistricts_split-by-district.zip` | Terpisah per kabupaten/kota (`04-subdistricts/<Province>/<District>.geojson`) | Sekitar 710 MiB |
| `official_05-villages_split-by-district.zip` | Terpisah per kabupaten/kota (`05-villages/<Province>/<District>.geojson`) | Sekitar 1,03 GiB |

### 4. Paket siap web *(Tingkat 04–05)* dan metadata rilis

| Nama file | Keterangan | Ukuran |
| --- | --- | --- |
| `high-detail_04-subdistricts_05-villages.zip` | Tingkat `2e-05°` (`04-subdistricts/<Province>/<District>.geojson` & `05-villages/<Province>/<District>.geojson`) | Sekitar 634 MiB |
| `simplified_04-subdistricts_05-villages.zip` | Tingkat `0.001°` (struktur folder yang sama) | Sekitar 454 MiB |
| `catalog.json` | Indeks terpadu kode Kemendagri, nama wilayah, dan jalur file di dalam arsip untuk seluruh 5 tingkat | Sekitar 852 KiB |
| `metadata_validation-reports.zip` | Manifest sumber dan laporan validasi geometri/cakupan per wilayah | Sekitar 487 KiB |
| `SHA256SUMS.txt` | Daftar checksum SHA-256 untuk seluruh 15 arsip di atas | Sekitar 1,6 KiB |

### Memverifikasi dan membaca file rilis

Periksa keutuhan file yang kamu unduh dengan `SHA256SUMS.txt` dari halaman rilis. Di Python, kamu juga bisa membaca satu wilayah langsung dari dalam file `.zip` tanpa mengekstrak seluruh arsip.

```bash
# Verifikasi checksum file rilis yang sudah diunduh
sha256sum -c SHA256SUMS.txt
```

```python
import geopandas as gpd

# Membaca satu kabupaten/kota versi utuh (0°) langsung dari dalam arsip zip
seribu = gpd.read_file(
    "zip://official_03-districts_split-by-district.zip!03-districts/Administrasi_Kepulauan_Seribu.geojson"
)

# Membaca seluruh desa/kelurahan dalam satu kabupaten/kota tanpa mengekstrak arsip penuh
solo_villages = gpd.read_file(
    "zip://official_05-villages_split-by-district.zip!05-villages/Jawa_Tengah/Kota_Surakarta.geojson"
)

# Mengambil data pada area tertentu saja (bbox) dari GeoPackage
bbox_df = gpd.read_file(
    "zip://official_all-levels_indonesia.gpkg.zip",
    layer="districts",
    bbox=(106.56, -5.78, 106.64, -5.72),
)
```

---

## Skema atribut dan catatan data

### Daftar atribut

| Nama atribut | Cakupan lapisan | Keterangan |
| --- | --- | --- |
| `WADMPR` | Provinsi ke bawah | Nama resmi provinsi |
| `WADMKK` | Kabupaten/kota ke bawah | Nama resmi kabupaten/kota |
| `WADMKC` | Kecamatan dan desa/kelurahan | Nama resmi kecamatan *(tingkat 04–05)* |
| `WADMKD` | Desa/kelurahan | Nama resmi desa/kelurahan *(tingkat 05)* |
| `KDPPUM` | Provinsi ke bawah | Kode wilayah provinsi Kemendagri (PUM) |
| `KDPKAB` | Kabupaten/kota ke bawah | Kode wilayah kabupaten/kota Kemendagri (PUM) |
| `KDCPUM` | Kecamatan dan desa/kelurahan | Kode wilayah kecamatan Kemendagri (PUM) *(tingkat 04–05)* |
| `KDEPUM` | Desa/kelurahan | Kode wilayah desa/kelurahan Kemendagri (PUM) *(tingkat 05)* |
| `KDPBPS` | Provinsi dan kabupaten/kota | Kode wilayah provinsi BPS (bisa bernilai `null` pada data sumber BIG 2026) |
| `KDBBPS` | Kabupaten/kota | Kode wilayah kabupaten/kota BPS (bisa bernilai `null` pada data sumber BIG 2026) |
| `name`, `iso_a2`, `iso_a3` | Nasional (`indonesia.geojson`) | `Indonesia`, `ID`, dan `IDN` |

Repositori pendamping [indonesia-kodepos](https://github.com/dmxsan/indonesia-kodepos) ([Rilis `v2026.12`](https://github.com/dmxsan/indonesia-kodepos/releases/tag/v2026.12)) menyimpan data kode pos dan auditnya. Gunakan `KDEPUM` untuk menggabungkannya dengan lapisan desa dan kelurahan dari rilis `v2026.06`, atau cari kode pos langsung di [XLab Boundary Explorer](https://lab.dmxsan.dev/indo-boundaries/).

### Catatan dataset (`v2026.06` dibanding `v2023.09`)

Berikut perubahan utama dan standar kualitas pada rilis Juni 2026:

- jumlah wilayah dan rekonsiliasi desa mengikuti data resmi 2026: 38 provinsi, 514 kabupaten/kota, 7.432 rekaman sumber kecamatan (7.285 pada GeoParquet detail tinggi), dan 84.503 rekaman sumber desa/kelurahan. Pada tingkat 01-03, sebanyak 21 poligon perairan dengan nilai `WADMKK` kosong (`null`) disaring keluar dan dicatat di [laporan sumber dan topologi `metadata/source.json`](metadata/source.json). Pada tingkat 05, sebanyak 84.503 rekaman sumber BIG terekonsiliasi menjadi 84.502 poligon valid detail tinggi (1 sliver `OBJECTID 18254` dihapus saat pembersihan geometri), 83.536 poligon berkode (966 poligon tanpa kode menyimpan `KDEPUM` bernilai `null`), dan 83.529 kode `KDEPUM` unik (7 poligon dengan `KDEPUM` ganda tetap dipertahankan saat *left join* banyak-ke-satu dengan `indonesia-kodepos`, dengan 3 entri relokasi memiliki `postcode` bernilai `null`). Pada tingkat 04-05, area sumber BIG yang belum teralokasi disimpan di `<Province>/_unassigned*.geojson`.
- penamaan wilayah mengikuti nomenklatur resmi BIG 2026, misalnya `Daerah_Khusus_Ibukota_Jakarta`, `Administrasi_Kepulauan_Seribu`, `Kota_Administrasi_Jakarta_*`, `Kota_Padangsidimpuan`, `Kota_Tanjungbalai`, `Mukomuko`, dan `Toli-Toli`. Anomali rilis lama seperti `None.geojson` dan nama wilayah yang tergabung sudah dibersihkan. Data versi 2023 tetap bisa kamu akses melalui tag Git `v2023.09`.
- nama kabupaten/kota yang kembar di dua provinsi dipisahkan otomatis. File di dalam `high-detail/03-districts/` memakai format `<WADMKK>__<WADMPR>.geojson` agar tidak saling menimpa.
- seluruh GeoJSON mematuhi standar RFC 7946. Data memakai koordinat 2D WGS84 (`EPSG:4326`), urutan titik poligon luar berlawanan arah jarum jam, geometri valid, dan validasi topologi yang tercatat di [catatan sumber `metadata/source.json`](metadata/source.json).

---

## Menjalankan pengolahan data di lokal

Kamu bisa membangun ulang seluruh data dari sumber resmi BIG dengan langkah berikut:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Unduh data mentah BIG beserta metadata XML ke raw-data/, lalu bangun processed-data/ dan dist/ (tingkat 01–03)
python scripts/ingest.py --download

# (Opsional) Sertakan unduhan & pengemasan tingkat 04-subdistricts dan 05-villages ke dist/
python scripts/ingest.py --download --include-lower-levels

# (Opsional) Bangun hanya tingkat 04–05 menggunakan metadata/catalog.json yang sudah ada
python scripts/ingest.py --download --lower-levels-only

# (Opsional) Tambahkan --skip-dist jika hanya ingin membangun processed-data/ tanpa arsip rilis dist/
python scripts/ingest.py --download --skip-dist

# 2. Periksa geometri, topologi, dan kelengkapan seluruh 593 file GeoJSON
python scripts/validate.py

# (Opsional) Validasi juga arsip rilis tingkat 04-05 dan SHA256SUMS.txt di dist/
python scripts/validate.py --lower-levels-dist dist

# 3. Bangun dan validasi paket kanonik 10 file GeoParquet 1.1 ke dist/geoparquet/
python scripts/geoparquet.py --output-dir dist/geoparquet --kodepos-csv ../indonesia-kodepos/data/kodepos.csv
python scripts/validate.py --geoparquet-dir dist/geoparquet --require-all-geoparquet

# 4. Jalankan pengujian unit (pipeline sintetis end-to-end, deteksi tumpang tindih, dan pengujian GeoParquet)
python -m unittest discover -s tests
```

---

## Sumber data, atribusi, dan lisensi

Informasi sumber data, ketentuan penggunaan, dan acuan sitasi tercantum di bawah ini:

- sumber resmi berasal dari Badan Informasi Geospasial (BIG) melalui [Ina-Geoportal](https://tanahair.indonesia.go.id/) dan [Geoportal BIG](https://geoportal.big.go.id/).
- dataset acuan adalah `BATAS_KABKOTA_AR_2026` ("Edisi Tahun 2026 Semester 1"), diperbarui pada 12 Juni 2026 dengan ID metadata `TASWIL5000020260612KABKOTA`.
- ketentuan lisensi ganda diatur dalam [file lisensi `LICENSE`](LICENSE). Seluruh kode pemrosesan di folder `scripts/` memakai lisensi MIT. Data geospasial batas wilayah tetap menjadi hak cipta © Badan Informasi Geospasial (BIG) dengan kewajiban mencantumkan BIG sebagai sumber data (penjualan ulang secara komersial atas data mentah BIG dibatasi; lihat `LICENSE` untuk rinciannya).
- metadata sitasi terstruktur untuk repositori ini dan dataset acuan BIG tersedia di [metadata sitasi `CITATION.cff`](CITATION.cff).

> "Data batas yang berstatus indikatif tidak dapat dijadikan referensi hukum."
