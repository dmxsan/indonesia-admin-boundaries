#!/usr/bin/env python3
"""Unit tests for canonical GeoParquet 1.1 export and validation."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import geopandas as gpd
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from shapely.geometry import Polygon

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
for _p in (str(REPO_ROOT), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import geoparquet  # noqa: E402
import ingest  # noqa: E402
import validate  # noqa: E402


def _rect(x0: float, y0: float, x1: float, y1: float) -> Polygon:
    return Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])


def _build_synthetic_workspace(root: Path) -> dict[str, Path]:
    """Create minimal synthetic inputs for all 10 canonical GeoParquet specs."""
    processed_dir = root / "processed-data"
    catalog_path = root / "metadata" / "catalog.json"
    official_gpkg = root / "raw-data" / "official_admin.gpkg"
    lower_zip = root / "raw-data" / "high-detail_04-subdistricts_05-villages.zip"
    kodepos_csv = root / "raw-data" / "kodepos.csv"

    # 2 provinces, 4 contiguous districts
    districts_rows = [
        {
            "WADMPR": "Provinsi Alpha",
            "WADMKK": "Kabupaten Alpha Satu",
            "KDPPUM": "11",
            "KDPKAB": "11.01",
            "KDPBPS": "11",
            "KDBBPS": "1101",
            "geometry": _rect(100.0, -2.0, 101.0, -1.0),
        },
        {
            "WADMPR": "Provinsi Alpha",
            "WADMKK": "Kabupaten Alpha Dua",
            "KDPPUM": "11",
            "KDPKAB": "11.02",
            "KDPBPS": "11",
            "KDBBPS": "1102",
            "geometry": _rect(101.0, -2.0, 102.0, -1.0),
        },
        {
            "WADMPR": "Provinsi Beta",
            "WADMKK": "Kabupaten Beta Satu",
            "KDPPUM": "33",
            "KDPKAB": "33.01",
            "KDPBPS": "33",
            "KDBBPS": "3301",
            "geometry": _rect(110.0, -8.0, 111.0, -7.0),
        },
        {
            "WADMPR": "Provinsi Beta",
            "WADMKK": "Kota Beta Dua",
            "KDPPUM": "33",
            "KDPKAB": "33.72",
            "KDPBPS": "33",
            "KDBBPS": "3372",
            "geometry": _rect(111.0, -8.0, 112.0, -7.0),
        },
    ]
    districts_full = gpd.GeoDataFrame(districts_rows, geometry="geometry", crs="EPSG:4326")
    official_gpkg.parent.mkdir(parents=True, exist_ok=True)
    districts_full.to_file(official_gpkg, layer="BATAS_KABKOTA_AR", driver="GPKG", engine="pyogrio")

    prov_code_cols = ["KDPPUM", "KDPBPS"]
    (
        country_simplified,
        provinces_simplified,
        districts_simplified,
        provinces_detail,
        _,
    ) = ingest.build_derived_tiers(
        districts_detail=districts_full,
        prov_code_cols=prov_code_cols,
        simplify_tolerance=0.001,
        precision=6,
        workers=1,
    )
    ingest.write_processed_outputs(
        output_dir=processed_dir,
        precision=6,
        country_simplified=country_simplified,
        provinces_simplified=provinces_simplified,
        districts_simplified=districts_simplified,
        provinces_detail=provinces_detail,
        districts_detail=districts_full,
    )
    catalog = ingest.build_catalog(
        provinces_detail=provinces_detail,
        districts_detail=districts_full,
        source_meta={"edition": "Synthetic 2026", "edition_date": "2026-06-12"},
        output_dir=processed_dir,
    )
    ingest.write_catalog(catalog, catalog_path)

    # 6 subdistricts across 2 provinces (intentionally missing WADMPR to test catalog enrichment)
    sub_features = []
    for idx in range(6):
        prov_code = "11" if idx < 3 else "33"
        dist_code = "11.01" if idx < 3 else "33.72"
        dist_name = "Kabupaten Alpha Satu" if idx < 3 else "Kota Beta Dua"
        base_x = 100.0 if idx < 3 else 110.78
        base_y = -1.9 if idx < 3 else -7.58
        x0 = base_x + (idx % 3) * 0.02
        sub_features.append(
            {
                "type": "Feature",
                "properties": {
                    "KDPPUM": prov_code,
                    "KDPKAB": dist_code,
                    "KDCPUM": f"{dist_code}.0{(idx % 3) + 1}",
                    "WADMKK": dist_name,
                    "WADMKC": f"Kecamatan {idx + 1}",
                },
                "geometry": shapely.geometry.mapping(_rect(x0, base_y, x0 + 0.015, base_y + 0.015)),
            }
        )

    # 22 villages: 18 unique coded, 2 rows sharing the same KDEPUM (duplicate polygon), 2 uncoded blank KDEPUM
    vil_features = []
    kodepos_lines = ["KDEPUM,province,regency,subdistrict,village,postcode,postcode_source"]
    seen_kdepum: set[str] = set()
    for idx in range(22):
        prov_code = "11" if idx < 11 else "33"
        prov_name = "Provinsi Alpha" if idx < 11 else "Provinsi Beta"
        dist_code = "11.01" if idx < 11 else "33.72"
        dist_name = "Kabupaten Alpha Satu" if idx < 11 else "Kota Beta Dua"
        sub_code = f"{dist_code}.0{(idx % 3) + 1}"
        if idx in (20, 21):
            kdepum = ""
        elif idx == 19:
            # Duplicate KDEPUM matching idx 18 to verify many-to-one preservation
            kdepum = "33.72.01.2019"
        else:
            kdepum = f"{sub_code}.20{idx + 1:02d}"
            if idx == 18:
                kdepum = "33.72.01.2019"

        base_x = 100.0 if idx < 11 else 110.79
        base_y = -1.8 if idx < 11 else -7.57
        x0 = base_x + (idx % 11) * 0.005
        vil_features.append(
            {
                "type": "Feature",
                "properties": {
                    "OBJECTID": idx + 1,
                    "KDPPUM": prov_code,
                    "KDPKAB": dist_code,
                    "KDCPUM": sub_code,
                    "KDEPUM": kdepum,
                    "KDEBPS": "",
                    "KDCBPS": "",
                    "WADMKK": dist_name,
                    "WADMKC": f"Kecamatan {(idx % 3) + 1}",
                    "WADMKD": f"Desa {idx + 1}",
                    "NAMOBJ": f"Desa {idx + 1}",
                    "TIPADM": 1,
                    "Status": "Batas Indikatif",
                    "REMARK": "Synthetic test",
                },
                "geometry": shapely.geometry.mapping(_rect(x0, base_y, x0 + 0.004, base_y + 0.004)),
            }
        )
        if kdepum and kdepum not in seen_kdepum:
            seen_kdepum.add(kdepum)
            postcode = "" if idx == 0 else ("57561" if idx == 18 else f"57{idx:03d}")
            source = "relocated_unconfirmed" if idx == 0 else "pos_indonesia_exact"
            kodepos_lines.append(
                f"{kdepum},{prov_name},{dist_name},Kecamatan {(idx % 3) + 1},Desa {idx + 1},{postcode},{source}"
            )

    kodepos_csv.write_text("\n".join(kodepos_lines) + "\n", encoding="utf-8")

    with zipfile.ZipFile(lower_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "04-subdistricts/Provinsi_Alpha/Kabupaten_Alpha_Satu.geojson",
            json.dumps({"type": "FeatureCollection", "features": sub_features[:3]}),
        )
        zf.writestr(
            "04-subdistricts/Provinsi_Beta/Kota_Beta_Dua.geojson",
            json.dumps({"type": "FeatureCollection", "features": sub_features[3:]}),
        )
        zf.writestr(
            "05-villages/Provinsi_Alpha/Kabupaten_Alpha_Satu.geojson",
            json.dumps({"type": "FeatureCollection", "features": vil_features[:11]}),
        )
        zf.writestr(
            "05-villages/Provinsi_Beta/Kota_Beta_Dua.geojson",
            json.dumps({"type": "FeatureCollection", "features": vil_features[11:]}),
        )

    return {
        "processed_dir": processed_dir,
        "catalog_path": catalog_path,
        "official_gpkg": official_gpkg,
        "lower_zip": lower_zip,
        "kodepos_csv": kodepos_csv,
    }


def _synthetic_specs() -> tuple[geoparquet.GeoParquetAssetSpec, ...]:
    """Keep canonical filenames and min_row_groups while scaling row_group_size to synthetic counts."""
    scaled = []
    for spec in geoparquet.CANONICAL_SPECS:
        if spec.level in {"03", "04", "05"}:
            scaled.append(replace(spec, row_group_size=2))
        else:
            scaled.append(spec)
    return tuple(scaled)


class TestGeoParquetExportAndValidation(unittest.TestCase):
    def test_full_10_spec_synthetic_export_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = _build_synthetic_workspace(root)
            out_dir = root / "dist" / "geoparquet"

            result = geoparquet.export_geoparquet_suite(
                processed_dir=paths["processed_dir"],
                catalog_path=paths["catalog_path"],
                official_gdb=paths["official_gpkg"],
                lower_zip=paths["lower_zip"],
                kodepos_csv=paths["kodepos_csv"],
                output_dir=out_dir,
                version=geoparquet.DEFAULT_VERSION,
                specs=_synthetic_specs(),
            )
            self.assertEqual(len(result["files"]), 10)
            self.assertTrue((out_dir / "manifest.json").is_file())
            self.assertTrue((out_dir / "SHA256SUMS.txt").is_file())

            # Validate against real CANONICAL_SPECS min_row_groups and schema contracts
            errors: list[str] = []
            summary = validate.validate_geoparquet_dir(
                out_dir,
                errors,
                version=geoparquet.DEFAULT_VERSION,
                require_all=True,
                check_expected_rows=False,
            )
            self.assertEqual(errors, [])
            self.assertEqual(summary["files_checked"], 10)
            self.assertEqual(summary["checksums_checked"], 11)

            # Verify level 04 WADMPR enrichment and multi-row-group chunking
            sub_path = out_dir / "04-subdistricts-high-detail-v2026.06.parquet"
            sub_pf = pq.ParquetFile(sub_path)
            self.assertGreaterEqual(sub_pf.num_row_groups, 2)
            sub_df = gpd.read_parquet(sub_path)
            self.assertEqual(len(sub_df), 6)
            self.assertEqual(set(sub_df["WADMPR"]), {"Provinsi Alpha", "Provinsi Beta"})

            # Verify level 05 duplicate KDEPUM preservation, uncoded nulls, and postcode join
            vil_path = out_dir / "05-villages-high-detail-v2026.06.parquet"
            vil_pf = pq.ParquetFile(vil_path)
            self.assertGreaterEqual(vil_pf.num_row_groups, 10)
            vil_df = gpd.read_parquet(vil_path)
            self.assertEqual(len(vil_df), 22)
            self.assertFalse(vil_df["WADMPR"].isna().any())
            dup_rows = vil_df.loc[vil_df["KDEPUM"] == "33.72.01.2019"]
            self.assertEqual(len(dup_rows), 2)
            self.assertEqual(list(dup_rows["postcode"]), ["57561", "57561"])
            self.assertEqual(list(dup_rows["postcode_source"]), ["pos_indonesia_exact", "pos_indonesia_exact"])
            uncoded_rows = vil_df.loc[vil_df["KDEPUM"].isna()]
            self.assertEqual(len(uncoded_rows), 2)
            self.assertTrue(uncoded_rows["postcode"].isna().all())
            self.assertTrue(uncoded_rows["postcode_source"].isna().all())

            # Verify CLI integration on validate.py
            rc = validate.main(
                [
                    "--data-dir",
                    str(paths["processed_dir"]),
                    "--no-metadata",
                    "--expected-provinces",
                    "2",
                    "--expected-districts",
                    "4",
                    "--geoparquet-dir",
                    str(out_dir),
                    "--require-all-geoparquet",
                ]
            )
            self.assertEqual(rc, 0)

    def test_negative_validators(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = _build_synthetic_workspace(root)
            out_dir = root / "dist" / "geoparquet"
            geoparquet.export_geoparquet_suite(
                processed_dir=paths["processed_dir"],
                catalog_path=paths["catalog_path"],
                official_gdb=paths["official_gpkg"],
                lower_zip=paths["lower_zip"],
                kodepos_csv=paths["kodepos_csv"],
                output_dir=out_dir,
                version=geoparquet.DEFAULT_VERSION,
                specs=_synthetic_specs(),
            )
            spec_map = validate._geoparquet_spec_map(geoparquet.DEFAULT_VERSION)

            # 1. Single-row-group rejection on multi-group level 05
            vil_name = "05-villages-high-detail-v2026.06.parquet"
            vil_gdf = gpd.read_parquet(out_dir / vil_name)
            bad_rg = root / vil_name
            vil_gdf.to_parquet(
                bad_rg,
                index=False,
                compression="zstd",
                schema_version="1.1.0",
                write_covering_bbox=True,
                row_group_size=10000,
            )
            errs: list[str] = []
            validate.validate_geoparquet_file(bad_rg, spec_map[vil_name], errs)
            self.assertTrue(any("at least 10 row group" in e for e in errs), errs)

            # 2. Missing covering.bbox rejection
            bad_bbox = root / "no_bbox.parquet"
            vil_gdf.to_parquet(
                bad_bbox,
                index=False,
                compression="zstd",
                schema_version="1.1.0",
                write_covering_bbox=False,
                row_group_size=2,
            )
            errs = []
            validate.validate_geoparquet_file(bad_bbox, spec_map[vil_name], errs)
            self.assertTrue(any("covering.bbox" in e for e in errs), errs)
            self.assertTrue(any("'bbox' covering struct column" in e for e in errs), errs)

            # 3. Wrong CRS rejection (EPSG:3857)
            bad_crs = root / "wrong_crs.parquet"
            vil_gdf.to_crs(epsg=3857).to_parquet(
                bad_crs,
                index=False,
                compression="zstd",
                schema_version="1.1.0",
                write_covering_bbox=True,
                row_group_size=2,
            )
            errs = []
            validate.validate_geoparquet_file(bad_crs, spec_map[vil_name], errs)
            self.assertTrue(any("EPSG:4326" in e for e in errs), errs)

            # 4. Missing WADMPR column rejection
            bad_wadmpr = root / "no_wadmpr.parquet"
            vil_gdf.drop(columns=["WADMPR"]).to_parquet(
                bad_wadmpr,
                index=False,
                compression="zstd",
                schema_version="1.1.0",
                write_covering_bbox=True,
                row_group_size=2,
            )
            errs = []
            validate.validate_geoparquet_file(bad_wadmpr, spec_map[vil_name], errs)
            self.assertTrue(any("missing required column 'WADMPR'" in e for e in errs), errs)

            # 5. 3D geometry rejection
            poly_3d = Polygon(
                [
                    (100.0, -1.0, 12.0),
                    (100.5, -1.0, 12.0),
                    (100.5, -0.5, 12.0),
                    (100.0, -0.5, 12.0),
                    (100.0, -1.0, 12.0),
                ]
            )
            gdf_3d = gpd.GeoDataFrame(
                [{"name": "Indonesia", "iso_a2": "ID", "iso_a3": "IDN", "geometry": poly_3d}],
                geometry="geometry",
                crs="EPSG:4326",
            )
            bad_3d = root / "01-national-simplified-v2026.06.parquet"
            gdf_3d.to_parquet(
                bad_3d,
                index=False,
                compression="zstd",
                schema_version="1.1.0",
                write_covering_bbox=True,
                row_group_size=1,
            )
            errs = []
            validate.validate_geoparquet_file(
                bad_3d, spec_map["01-national-simplified-v2026.06.parquet"], errs
            )
            self.assertTrue(any("3D geometry found" in e for e in errs), errs)

            # 6. SHA-256 mismatch rejection
            sums_path = out_dir / "SHA256SUMS.txt"
            original_sums = sums_path.read_text(encoding="utf-8")
            sums_path.write_text(
                original_sums.replace(original_sums[:8], "00000000", 1),
                encoding="utf-8",
            )
            errs = []
            validate.validate_geoparquet_dir(out_dir, errs, require_all=True)
            self.assertTrue(any("SHA-256 mismatch" in e for e in errs), errs)

            # 7. Duplicate KDEPUM in kodepos.csv rejected by loader
            dup_csv = root / "dup_kodepos.csv"
            dup_csv.write_text(
                "KDEPUM,postcode,postcode_source\n"
                "11.01.01.2001,23773,pos_indonesia_exact\n"
                "11.01.01.2001,23774,pos_indonesia_exact\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                geoparquet.load_kodepos_table(dup_csv)

            # 8. Empty {} and null GeoParquet 'geo' metadata rejected
            base_table = pq.read_table(out_dir / "01-national-simplified-v2026.06.parquet")
            for bad_label, bad_geo_bytes in (("empty_geo.parquet", b"{}"), ("null_geo.parquet", b"null")):
                bad_meta = dict(base_table.schema.metadata or {})
                bad_meta[b"geo"] = bad_geo_bytes
                bad_path = root / bad_label
                pq.write_table(
                    base_table.replace_schema_metadata(bad_meta),
                    bad_path,
                    compression="zstd",
                    row_group_size=1,
                )
                errs = []
                validate.validate_geoparquet_file(bad_path, None, errs)
                self.assertTrue(len(errs) > 0, f"Expected errors for {bad_label}, got none")

            # 9. Valid-WGS84 but shifted row bbox mismatching geometry bounds rejected
            shifted_tbl = pq.read_table(out_dir / "01-national-simplified-v2026.06.parquet")
            bbox_idx = shifted_tbl.schema.get_field_index("bbox")
            orig_bbox = shifted_tbl.column(bbox_idx).to_pylist()[0]
            shifted_bbox = pa.array(
                [
                    {
                        "xmin": orig_bbox["xmin"] + 0.01,
                        "ymin": orig_bbox["ymin"],
                        "xmax": orig_bbox["xmax"] + 0.01,
                        "ymax": orig_bbox["ymax"],
                    }
                ],
                type=shifted_tbl.schema.field("bbox").type,
            )
            bad_row_bbox = root / "shifted_row_bbox.parquet"
            pq.write_table(
                shifted_tbl.set_column(bbox_idx, "bbox", shifted_bbox),
                bad_row_bbox,
                compression="zstd",
                row_group_size=1,
            )
            errs = []
            validate.validate_geoparquet_file(bad_row_bbox, None, errs)
            self.assertTrue(any("do not match geometry bounds" in e for e in errs), errs)

            # 10. Mismatched manifest.json bbox vs Parquet geo.bbox rejected
            sums_path.write_text(original_sums, encoding="utf-8")
            manifest_path = out_dir / "manifest.json"
            original_manifest = manifest_path.read_text(encoding="utf-8")
            manifest_data = json.loads(original_manifest)
            manifest_data["files"][0]["bbox"][0] += 0.01
            manifest_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")
            errs = []
            validate.validate_geoparquet_dir(out_dir, errs, require_all=True)
            self.assertTrue(any("does not match Parquet geo.bbox" in e for e in errs), errs)
            manifest_path.write_text(original_manifest, encoding="utf-8")

            # 11. Filtered subset export preserves verified untouched entries in existing dir
            subset_result = geoparquet.export_geoparquet_suite(
                processed_dir=paths["processed_dir"],
                catalog_path=paths["catalog_path"],
                official_gdb=paths["official_gpkg"],
                lower_zip=paths["lower_zip"],
                kodepos_csv=paths["kodepos_csv"],
                output_dir=out_dir,
                version=geoparquet.DEFAULT_VERSION,
                specs=_synthetic_specs(),
                levels={"01"},
                tiers={"simplified"},
            )
            self.assertEqual(len(subset_result["files"]), 10)
            errs = []
            subset_summary = validate.validate_geoparquet_dir(out_dir, errs, require_all=True)
            self.assertEqual(errs, [])
            self.assertEqual(subset_summary["files_checked"], 10)

            # 12. Unselected unmanifested Parquet file causes subset export to fail closed
            (out_dir / "stray.parquet").write_bytes(b"stray")
            with self.assertRaises(ValueError):
                geoparquet.export_geoparquet_suite(
                    processed_dir=paths["processed_dir"],
                    catalog_path=paths["catalog_path"],
                    official_gdb=paths["official_gpkg"],
                    lower_zip=paths["lower_zip"],
                    kodepos_csv=paths["kodepos_csv"],
                    output_dir=out_dir,
                    version=geoparquet.DEFAULT_VERSION,
                    specs=_synthetic_specs(),
                    levels={"01"},
                    tiers={"simplified"},
                )

    def test_validate_imports_cleanly_without_pyarrow(self) -> None:
        probe = (
            "import sys; "
            "sys.modules['pyarrow'] = None; "
            "sys.modules['pyarrow.parquet'] = None; "
            f"sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
            "import validate; "
            "assert 'pyarrow' not in {k for k, v in sys.modules.items() if v is not None}"
        )
        proc = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}")


if __name__ == "__main__":
    unittest.main()
