#!/usr/bin/env python3
"""Export canonical GeoParquet 1.1 administrative boundary files and manifests."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any, Sequence
import zipfile

import geopandas as gpd
import pandas as pd
import pyarrow.parquet as pq
import shapely
from shapely.geometry import shape

try:
    from scripts import ingest
except ImportError:
    import ingest

DEFAULT_VERSION = "v2026.06"
DEFAULT_COMPRESSION = "zstd"
GEOPARQUET_VERSION = "1.1.0"
VALID_TIERS = ("simplified", "high-detail", "official")
VALID_LEVELS = ("01", "02", "03", "04", "05")
DEFAULT_KODEPOS_CSV = Path("../indonesia-kodepos/data/kodepos.csv")


@dataclass(frozen=True)
class GeoParquetAssetSpec:
    """Declarative specification for one canonical GeoParquet release asset."""

    level: str
    slug: str
    tier: str
    sort_cols: tuple[str, ...]
    row_group_size: int
    min_row_groups: int
    expected_rows: int | None
    required_columns: tuple[str, ...]

    def filename(self, version: str = DEFAULT_VERSION) -> str:
        """Return the canonical parquet filename for the given release version."""
        return f"{self.level}-{self.slug}-{self.tier}-{version}.parquet"


CANONICAL_SPECS: tuple[GeoParquetAssetSpec, ...] = (
    GeoParquetAssetSpec(
        level="01",
        slug="national",
        tier="simplified",
        sort_cols=(),
        row_group_size=1,
        min_row_groups=1,
        expected_rows=1,
        required_columns=("name", "iso_a2", "iso_a3"),
    ),
    GeoParquetAssetSpec(
        level="01",
        slug="national",
        tier="official",
        sort_cols=(),
        row_group_size=1,
        min_row_groups=1,
        expected_rows=1,
        required_columns=("name", "iso_a2", "iso_a3"),
    ),
    GeoParquetAssetSpec(
        level="02",
        slug="provinces",
        tier="simplified",
        sort_cols=("KDPPUM",),
        row_group_size=38,
        min_row_groups=1,
        expected_rows=38,
        required_columns=("WADMPR", "KDPPUM"),
    ),
    GeoParquetAssetSpec(
        level="02",
        slug="provinces",
        tier="high-detail",
        sort_cols=("KDPPUM",),
        row_group_size=38,
        min_row_groups=1,
        expected_rows=38,
        required_columns=("WADMPR", "KDPPUM"),
    ),
    GeoParquetAssetSpec(
        level="02",
        slug="provinces",
        tier="official",
        sort_cols=("KDPPUM",),
        row_group_size=38,
        min_row_groups=1,
        expected_rows=38,
        required_columns=("WADMPR", "KDPPUM"),
    ),
    GeoParquetAssetSpec(
        level="03",
        slug="districts",
        tier="simplified",
        sort_cols=("KDPPUM", "KDPKAB"),
        row_group_size=128,
        min_row_groups=2,
        expected_rows=514,
        required_columns=("WADMPR", "WADMKK", "KDPPUM", "KDPKAB"),
    ),
    GeoParquetAssetSpec(
        level="03",
        slug="districts",
        tier="high-detail",
        sort_cols=("KDPPUM", "KDPKAB"),
        row_group_size=128,
        min_row_groups=2,
        expected_rows=514,
        required_columns=("WADMPR", "WADMKK", "KDPPUM", "KDPKAB"),
    ),
    GeoParquetAssetSpec(
        level="03",
        slug="districts",
        tier="official",
        sort_cols=("KDPPUM", "KDPKAB"),
        row_group_size=128,
        min_row_groups=2,
        expected_rows=514,
        required_columns=("WADMPR", "WADMKK", "KDPPUM", "KDPKAB"),
    ),
    GeoParquetAssetSpec(
        level="04",
        slug="subdistricts",
        tier="high-detail",
        sort_cols=("KDPPUM", "KDPKAB", "KDCPUM"),
        row_group_size=1000,
        min_row_groups=2,
        expected_rows=7285,
        required_columns=("WADMPR", "WADMKK", "WADMKC", "KDPPUM", "KDPKAB", "KDCPUM"),
    ),
    GeoParquetAssetSpec(
        level="05",
        slug="villages",
        tier="high-detail",
        sort_cols=("KDPPUM", "KDPKAB", "KDCPUM", "KDEPUM"),
        row_group_size=3000,
        min_row_groups=10,
        expected_rows=84502,
        required_columns=(
            "WADMPR",
            "WADMKK",
            "WADMKC",
            "WADMKD",
            "KDPPUM",
            "KDPKAB",
            "KDCPUM",
            "KDEPUM",
            "postcode",
            "postcode_source",
        ),
    ),
)

LEVEL04_COL_ORDER = ("KDPPUM", "KDPKAB", "KDCPUM", "WADMPR", "WADMKK", "WADMKC")
LEVEL05_COL_ORDER = (
    "OBJECTID",
    "KDPPUM",
    "KDPKAB",
    "KDCPUM",
    "KDEPUM",
    "KDEBPS",
    "KDCBPS",
    "WADMPR",
    "WADMKK",
    "WADMKC",
    "WADMKD",
    "NAMOBJ",
    "TIPADM",
    "Status",
    "REMARK",
    "postcode",
    "postcode_source",
)


def _parse_filter_tokens(values: Sequence[str] | None, allowed: tuple[str, ...], flag_name: str) -> set[str] | None:
    if not values:
        return None
    tokens: set[str] = set()
    for raw in values:
        for part in str(raw).split(","):
            item = part.strip()
            if not item:
                continue
            if item not in allowed:
                raise ValueError(f"Invalid value {item!r} for {flag_name}; expected one of {allowed}.")
            tokens.add(item)
    return tokens or None


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for GeoParquet export and validation."""
    parser = argparse.ArgumentParser(
        description="Build and validate the canonical 10-file GeoParquet 1.1 release suite."
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=Path("processed-data"),
        help="Processed GeoJSON directory for simplified and high-detail levels 01-03.",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=Path("metadata/catalog.json"),
        help="Catalog manifest JSON used to map KDPPUM codes to WADMPR names.",
    )
    parser.add_argument(
        "--official-gdb",
        type=Path,
        default=Path("raw-data/BATASWILAYAH_KABKOTA_20260601.gdb.zip"),
        help="Official full-resolution BIG archive (.gdb.zip, .gdb, .gpkg, or .geojson).",
    )
    parser.add_argument(
        "--lower-zip",
        type=Path,
        default=Path("raw-data/high-detail_04-subdistricts_05-villages.zip"),
        help="High-detail level 04-05 ZIP archive containing per-district GeoJSON files.",
    )
    parser.add_argument(
        "--kodepos-csv",
        type=Path,
        default=DEFAULT_KODEPOS_CSV,
        help="Path to indonesia-kodepos CSV table keyed by unique KDEPUM.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dist/geoparquet"),
        help="Destination directory for GeoParquet files, manifest.json, and SHA256SUMS.txt.",
    )
    parser.add_argument(
        "--version",
        default=DEFAULT_VERSION,
        help="Release version suffix used in output filenames and manifest.json.",
    )
    parser.add_argument(
        "--tiers",
        nargs="+",
        default=None,
        help="Optional subset of tiers to export (simplified, high-detail, official).",
    )
    parser.add_argument(
        "--levels",
        nargs="+",
        default=None,
        help="Optional subset of levels to export (01, 02, 03, 04, 05).",
    )
    parser.add_argument(
        "--skip-official",
        action="store_true",
        help="Skip building official tier files from --official-gdb.",
    )
    parser.add_argument(
        "--skip-lower",
        action="store_true",
        help="Skip building levels 04 and 05 from --lower-zip.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate existing GeoParquet outputs in --output-dir without exporting.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        args.tier_filter = _parse_filter_tokens(args.tiers, VALID_TIERS, "--tiers")
        args.level_filter = _parse_filter_tokens(args.levels, VALID_LEVELS, "--levels")
    except ValueError as exc:
        parser.error(str(exc))
    return args


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _clean_optional_str(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "nan"}:
        return None
    return text


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".part")
    with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.replace(tmp_path, path)


def load_province_name_map(catalog_path: Path) -> dict[str, str]:
    """Load KDPPUM -> WADMPR mapping from metadata/catalog.json."""
    if not catalog_path.is_file():
        raise FileNotFoundError(f"Catalog file does not exist: {catalog_path}")
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    mapping: dict[str, str] = {}
    for entry in payload.get("provinces", []):
        code = _clean_optional_str(entry.get("KDPPUM"))
        name = _clean_optional_str(entry.get("WADMPR"))
        if code and name:
            mapping[code] = name
    if not mapping:
        raise ValueError(f"No KDPPUM -> WADMPR entries found in {catalog_path}")
    return mapping


def load_kodepos_table(kodepos_csv: Path) -> pd.DataFrame:
    """Load indonesia-kodepos CSV with strict string typing and unique KDEPUM enforcement."""
    if not kodepos_csv.is_file():
        raise FileNotFoundError(f"Kodepos CSV does not exist: {kodepos_csv}")
    df = pd.read_csv(kodepos_csv, dtype=str, keep_default_na=False)
    required = {"KDEPUM", "postcode", "postcode_source"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"Kodepos CSV {kodepos_csv} is missing required columns: {missing}")

    out = pd.DataFrame(
        {
            "KDEPUM": df["KDEPUM"].map(_clean_optional_str),
            "postcode": df["postcode"].map(_clean_optional_str),
            "postcode_source": df["postcode_source"].map(_clean_optional_str),
        }
    )
    if out["KDEPUM"].isna().any():
        raise ValueError(f"Kodepos CSV {kodepos_csv} contains blank KDEPUM values.")
    unique_count = int(out["KDEPUM"].nunique())
    if unique_count != len(out):
        raise ValueError(
            f"Kodepos CSV {kodepos_csv} has duplicate KDEPUM keys: {len(out)} rows vs {unique_count} unique."
        )
    return out


def _normalize_geodataframe(
    gdf: gpd.GeoDataFrame,
    sort_cols: tuple[str, ...],
    column_order: Sequence[str] | None = None,
) -> gpd.GeoDataFrame:
    """Ensure EPSG:4326 2D valid polygonal geometries, canonical sorting, and clean nullable columns."""
    out = gdf.copy()
    if out.geometry.name != "geometry":
        out = out.rename_geometry("geometry")
    if out.crs is None:
        out = out.set_crs(epsg=4326)
    elif out.crs.to_epsg() != 4326:
        out = out.to_crs(epsg=4326)
    if "bbox" in out.columns:
        out = out.drop(columns=["bbox"])

    cleaned_geoms: list[Any] = []
    for idx, geom in enumerate(out.geometry.tolist()):
        if geom is None or geom.is_empty:
            raise ValueError(f"Null or empty geometry at row {idx}.")
        geom_2d = shapely.force_2d(geom)
        if not geom_2d.is_valid:
            repaired = ingest.clean_geometry(geom_2d, precision=None)
            if repaired is None or repaired.is_empty or not repaired.is_valid:
                raise ValueError(f"Invalid geometry could not be repaired at row {idx}.")
            geom_2d = repaired
        if geom_2d.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Expected Polygon or MultiPolygon at row {idx}, got {geom_2d.geom_type}.")
        cleaned_geoms.append(geom_2d)
    out["geometry"] = cleaned_geoms
    out = out.set_crs(epsg=4326, allow_override=True)

    for col in out.columns:
        if col == "geometry":
            continue
        dtype = out[col].dtype
        if pd.api.types.is_object_dtype(dtype) or pd.api.types.is_string_dtype(dtype):
            out[col] = out[col].map(_clean_optional_str)

    if sort_cols:
        missing_sort = [col for col in sort_cols if col not in out.columns]
        if missing_sort:
            raise ValueError(f"Cannot sort by missing columns: {missing_sort}")
        out = out.sort_values(list(sort_cols), kind="mergesort", na_position="last").reset_index(drop=True)
    else:
        out = out.reset_index(drop=True)

    if column_order is not None:
        ordered = [col for col in column_order if col in out.columns]
        extras = [col for col in out.columns if col not in ordered and col != "geometry"]
        out = out[[*ordered, *extras, "geometry"]]
    else:
        non_geom = [col for col in out.columns if col != "geometry"]
        out = out[[*non_geom, "geometry"]]

    return gpd.GeoDataFrame(out, geometry="geometry", crs="EPSG:4326")


def _load_geojson_file(path: Path) -> gpd.GeoDataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"GeoJSON file does not exist: {path}")
    return gpd.read_file(path, engine="pyogrio")


def _load_geojson_directory(directory: Path) -> gpd.GeoDataFrame:
    if not directory.is_dir():
        raise FileNotFoundError(f"GeoJSON directory does not exist: {directory}")
    files = sorted(directory.glob("*.geojson"))
    if not files:
        raise FileNotFoundError(f"No GeoJSON files found in {directory}")
    rows: list[dict[str, Any]] = []
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for feat in payload.get("features", []):
            props = dict(feat.get("properties") or {})
            props["geometry"] = shape(feat["geometry"])
            rows.append(props)
    if not rows:
        raise ValueError(f"No features loaded from {directory}")
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def _load_lower_zip_level(zip_path: Path, prefix: str, province_name_map: dict[str, str]) -> gpd.GeoDataFrame:
    if not zip_path.is_file():
        raise FileNotFoundError(f"Lower-level ZIP does not exist: {zip_path}")
    rows: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = sorted(
            name
            for name in zf.namelist()
            if name.startswith(prefix) and name.endswith(".geojson")
        )
        if not members:
            raise FileNotFoundError(f"No GeoJSON members matching '{prefix}*.geojson' inside {zip_path}")
        for member in members:
            payload = json.loads(zf.read(member))
            for feat in payload.get("features", []):
                props = dict(feat.get("properties") or {})
                kdppum = _clean_optional_str(props.get("KDPPUM"))
                wadmpr = _clean_optional_str(props.get("WADMPR"))
                if not wadmpr and kdppum:
                    wadmpr = province_name_map.get(kdppum)
                if not wadmpr:
                    raise ValueError(
                        f"Missing WADMPR mapping for KDPPUM={kdppum!r} in {zip_path.name}!{member}"
                    )
                props["KDPPUM"] = kdppum
                props["WADMPR"] = wadmpr
                props["geometry"] = shape(feat["geometry"])
                rows.append(props)
    if not rows:
        raise ValueError(f"No features loaded for prefix '{prefix}' from {zip_path}")
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def _enrich_villages_with_kodepos(villages_gdf: gpd.GeoDataFrame, kodepos_df: pd.DataFrame) -> gpd.GeoDataFrame:
    before_rows = len(villages_gdf)
    out = villages_gdf.copy()
    if "KDEPUM" not in out.columns:
        raise ValueError("Villages GeoDataFrame is missing required 'KDEPUM' column.")
    out["KDEPUM"] = out["KDEPUM"].map(_clean_optional_str)
    for drop_col in ("postcode", "postcode_source"):
        if drop_col in out.columns:
            out = out.drop(columns=[drop_col])

    merged = out.merge(
        kodepos_df[["KDEPUM", "postcode", "postcode_source"]],
        on="KDEPUM",
        how="left",
        validate="many_to_one",
    )
    if len(merged) != before_rows:
        raise ValueError(
            f"Kodepos left join changed village row count: {before_rows} -> {len(merged)}."
        )
    merged["postcode"] = merged["postcode"].map(_clean_optional_str)
    merged["postcode_source"] = merged["postcode_source"].map(_clean_optional_str)
    return gpd.GeoDataFrame(merged, geometry="geometry", crs=villages_gdf.crs or "EPSG:4326")


def _load_official_frames(
    official_gdb: Path,
    need_national: bool,
    need_provinces: bool,
    need_districts: bool,
) -> dict[str, gpd.GeoDataFrame]:
    """Load official level 03 districts from GDB and dissolve level 02 provinces and level 01 national."""
    if not official_gdb.exists():
        raise FileNotFoundError(f"Official GDB source does not exist: {official_gdb}")

    with tempfile.TemporaryDirectory(prefix="geoparquet_gdb_") as tmp_dir:
        if official_gdb.is_file() and official_gdb.suffix.lower() == ".zip":
            dataset_path = ingest.extract_zip_safely(official_gdb, Path(tmp_dir))
        else:
            dataset_path = official_gdb
        layer_name = ingest.select_layer(dataset_path, None)
        districts_full, _ = ingest.load_full_districts(dataset_path, layer_name)

    frames: dict[str, gpd.GeoDataFrame] = {}
    if need_districts:
        frames["03"] = districts_full

    if need_provinces or need_national:
        code_cols = ["WADMPR", *[c for c in ingest.PROVINCE_CODE_COLS if c in districts_full.columns and c != "KDPPUM"]]
        provinces_full = ingest.dissolve_coverage_by(
            districts_full,
            "KDPPUM",
            code_cols,
            precision=None,
            workers=1,
        )
        ordered_prov_cols = [c for c in ("WADMPR", "KDPPUM", "KDPBPS") if c in provinces_full.columns]
        extra_prov_cols = [c for c in provinces_full.columns if c not in ordered_prov_cols and c != "geometry"]
        provinces_full = gpd.GeoDataFrame(
            provinces_full[[*ordered_prov_cols, *extra_prov_cols, "geometry"]],
            geometry="geometry",
            crs="EPSG:4326",
        )
        if need_provinces:
            frames["02"] = provinces_full

        if need_national:
            country_geom = ingest.clean_geometry(
                ingest._safe_coverage_union(list(provinces_full["geometry"])),
                precision=None,
            )
            if country_geom is None:
                raise ValueError("Failed to dissolve official provinces into national outline.")
            frames["01"] = gpd.GeoDataFrame(
                [{"name": "Indonesia", "iso_a2": "ID", "iso_a3": "IDN", "geometry": country_geom}],
                geometry="geometry",
                crs="EPSG:4326",
            )
        if not need_provinces:
            del provinces_full
            gc.collect()

    if not need_districts:
        del districts_full
        gc.collect()

    return frames


def _geometry_compressed_bytes(parquet_file: pq.ParquetFile) -> int:
    total = 0
    meta = parquet_file.metadata
    for rg_idx in range(meta.num_row_groups):
        rg = meta.row_group(rg_idx)
        for col_idx in range(rg.num_columns):
            col = rg.column(col_idx)
            if col.path_in_schema == "geometry":
                total += int(col.total_compressed_size)
    return total


def write_geoparquet_asset(
    gdf: gpd.GeoDataFrame,
    spec: GeoParquetAssetSpec,
    output_dir: Path,
    version: str = DEFAULT_VERSION,
) -> dict[str, Any]:
    """Write one GeoParquet 1.1 ZSTD file with covering bbox and return its manifest entry."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / spec.filename(version)
    tmp_path = out_path.with_suffix(".parquet.part")

    gdf.to_parquet(
        tmp_path,
        index=False,
        compression=DEFAULT_COMPRESSION,
        schema_version=GEOPARQUET_VERSION,
        write_covering_bbox=True,
        row_group_size=spec.row_group_size,
    )
    os.replace(tmp_path, out_path)

    pf = pq.ParquetFile(out_path)
    geo_raw = pf.schema_arrow.metadata.get(b"geo") if pf.schema_arrow.metadata else None
    if geo_raw is None:
        raise ValueError(f"Generated Parquet file {out_path} is missing GeoParquet 'geo' metadata.")
    geo_meta = json.loads(geo_raw.decode("utf-8"))
    bbox = geo_meta["columns"]["geometry"]["bbox"]
    geom_compressed_bytes = _geometry_compressed_bytes(pf)
    entry = {
        "level": spec.level,
        "tier": spec.tier,
        "filename": out_path.name,
        "rows": int(pf.metadata.num_rows),
        "row_groups": int(pf.num_row_groups),
        "row_group_size": int(spec.row_group_size),
        "size_bytes": int(out_path.stat().st_size),
        "geometry_compressed_bytes": int(geom_compressed_bytes),
        "sha256": _sha256_file(out_path),
        "bbox": [float(v) for v in bbox],
        "columns": list(pf.schema_arrow.names),
        "geoparquet_version": str(geo_meta.get("version", GEOPARQUET_VERSION)),
        "compression": DEFAULT_COMPRESSION,
    }
    return entry


def select_specs(
    specs: Sequence[GeoParquetAssetSpec] = CANONICAL_SPECS,
    *,
    tiers: set[str] | None = None,
    levels: set[str] | None = None,
    skip_official: bool = False,
    skip_lower: bool = False,
) -> list[GeoParquetAssetSpec]:
    """Filter canonical GeoParquet specs based on CLI selection flags."""
    selected: list[GeoParquetAssetSpec] = []
    for spec in specs:
        if skip_official and spec.tier == "official":
            continue
        if skip_lower and spec.level in {"04", "05"}:
            continue
        if tiers is not None and spec.tier not in tiers:
            continue
        if levels is not None and spec.level not in levels:
            continue
        selected.append(spec)
    return selected


def write_manifest_and_checksums(
    output_dir: Path,
    version: str,
    entries: Sequence[dict[str, Any]],
) -> tuple[Path, Path]:
    """Write deterministic manifest.json and SHA256SUMS.txt in output_dir."""
    manifest = {
        "version": version,
        "geoparquet_version": GEOPARQUET_VERSION,
        "compression": DEFAULT_COMPRESSION,
        "crs": "EPSG:4326",
        "files": list(entries),
    }
    manifest_path = output_dir / "manifest.json"
    _atomic_write_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    checksum_map = {str(item["filename"]): str(item["sha256"]) for item in entries}
    checksum_map["manifest.json"] = _sha256_file(manifest_path)
    sums_lines = [f"{checksum_map[name]}  {name}\n" for name in sorted(checksum_map)]
    sums_path = output_dir / "SHA256SUMS.txt"
    _atomic_write_text(sums_path, "".join(sums_lines))
    return manifest_path, sums_path


def export_geoparquet_suite(
    *,
    processed_dir: Path,
    catalog_path: Path,
    official_gdb: Path,
    lower_zip: Path,
    kodepos_csv: Path,
    output_dir: Path,
    version: str = DEFAULT_VERSION,
    specs: Sequence[GeoParquetAssetSpec] = CANONICAL_SPECS,
    tiers: set[str] | None = None,
    levels: set[str] | None = None,
    skip_official: bool = False,
    skip_lower: bool = False,
) -> dict[str, Any]:
    """Export all selected canonical GeoParquet 1.1 files, manifest.json, and SHA256SUMS.txt."""
    selected = select_specs(
        specs,
        tiers=tiers,
        levels=levels,
        skip_official=skip_official,
        skip_lower=skip_lower,
    )
    if not selected:
        raise ValueError("No GeoParquet specs matched the requested filter options.")

    output_dir.mkdir(parents=True, exist_ok=True)
    need_official_levels = {s.level for s in selected if s.tier == "official"}
    official_frames: dict[str, gpd.GeoDataFrame] = {}
    if need_official_levels:
        print(f"Loading official GDB levels {sorted(need_official_levels)} from {official_gdb}...", flush=True)
        official_frames = _load_official_frames(
            official_gdb=official_gdb,
            need_national="01" in need_official_levels,
            need_provinces="02" in need_official_levels,
            need_districts="03" in need_official_levels,
        )

    province_name_map: dict[str, str] | None = None
    if any(s.level in {"04", "05"} for s in selected):
        province_name_map = load_province_name_map(catalog_path)

    kodepos_df: pd.DataFrame | None = None
    if any(s.level == "05" for s in selected):
        kodepos_df = load_kodepos_table(kodepos_csv)

    entries: list[dict[str, Any]] = []
    for spec in selected:
        print(f"Building {spec.filename(version)} (level={spec.level}, tier={spec.tier})...", flush=True)
        col_order: Sequence[str] | None = None
        if spec.tier == "simplified" and spec.level == "01":
            raw_gdf = _load_geojson_file(processed_dir / "simplified" / "01-national" / "indonesia.geojson")
        elif spec.tier == "simplified" and spec.level == "02":
            raw_gdf = _load_geojson_file(processed_dir / "simplified" / "02-provinces" / "indonesia_provinces.geojson")
        elif spec.tier == "simplified" and spec.level == "03":
            raw_gdf = _load_geojson_file(processed_dir / "simplified" / "03-districts" / "indonesia_districts.geojson")
        elif spec.tier == "high-detail" and spec.level == "02":
            raw_gdf = _load_geojson_directory(processed_dir / "high-detail" / "02-provinces" / "province-only")
        elif spec.tier == "high-detail" and spec.level == "03":
            raw_gdf = _load_geojson_directory(processed_dir / "high-detail" / "03-districts")
        elif spec.tier == "official" and spec.level in {"01", "02", "03"}:
            raw_gdf = official_frames.pop(spec.level)
        elif spec.tier == "high-detail" and spec.level == "04":
            assert province_name_map is not None
            raw_gdf = _load_lower_zip_level(lower_zip, "04-subdistricts/", province_name_map)
            col_order = LEVEL04_COL_ORDER
        elif spec.tier == "high-detail" and spec.level == "05":
            assert province_name_map is not None
            assert kodepos_df is not None
            raw_gdf = _load_lower_zip_level(lower_zip, "05-villages/", province_name_map)
            raw_gdf = _enrich_villages_with_kodepos(raw_gdf, kodepos_df)
            col_order = LEVEL05_COL_ORDER
        else:
            raise ValueError(f"Unsupported spec combination: level={spec.level}, tier={spec.tier}")

        normalized = _normalize_geodataframe(raw_gdf, spec.sort_cols, column_order=col_order)
        del raw_gdf
        entry = write_geoparquet_asset(normalized, spec, output_dir, version=version)
        del normalized
        gc.collect()
        entries.append(entry)
        print(
            f"Wrote {entry['filename']}: {entry['rows']} rows, {entry['row_groups']} row groups, "
            f"{entry['size_bytes'] / (1024 * 1024):.2f} MiB.",
            flush=True,
        )

    written_names = {str(item["filename"]) for item in entries}
    untouched_files = sorted(
        path.name for path in output_dir.glob("*.parquet") if path.name not in written_names
    )
    if untouched_files:
        existing_manifest_path = output_dir / "manifest.json"
        if not existing_manifest_path.is_file():
            raise ValueError(
                f"Output directory contains unselected Parquet file(s) without manifest.json: "
                f"{untouched_files}. Run a full export or use a clean --output-dir."
            )
        existing_manifest = json.loads(existing_manifest_path.read_text(encoding="utf-8"))
        if not isinstance(existing_manifest, dict) or existing_manifest.get("version") != version:
            raise ValueError(
                f"Existing manifest.json version does not match {version!r} while unselected "
                f"Parquet file(s) remain: {untouched_files}. Run a full export or use a clean --output-dir."
            )
        existing_by_name = {
            str(item["filename"]): item
            for item in existing_manifest.get("files", [])
            if isinstance(item, dict) and item.get("filename")
        }
        preserved: list[dict[str, Any]] = []
        for fname in untouched_files:
            prev_entry = existing_by_name.get(fname)
            fpath = output_dir / fname
            if prev_entry is None:
                raise ValueError(
                    f"Unselected Parquet file {fname} is missing from existing manifest.json. "
                    "Run a full export or use a clean --output-dir."
                )
            if (
                prev_entry.get("size_bytes") != int(fpath.stat().st_size)
                or prev_entry.get("sha256") != _sha256_file(fpath)
            ):
                raise ValueError(
                    f"Unselected Parquet file {fname} failed existing manifest size/SHA-256 parity. "
                    "Run a full export or use a clean --output-dir."
                )
            preserved.append(prev_entry)
        order_index = {spec.filename(version): idx for idx, spec in enumerate(specs)}
        entries = sorted(
            [*entries, *preserved],
            key=lambda item: (order_index.get(str(item["filename"]), len(order_index)), str(item["filename"])),
        )

    manifest_path, sums_path = write_manifest_and_checksums(output_dir, version, entries)
    print(f"Wrote {manifest_path.name} and {sums_path.name} in {output_dir}.", flush=True)
    return {
        "version": version,
        "output_dir": str(output_dir),
        "manifest_path": str(manifest_path),
        "checksums_path": str(sums_path),
        "files": entries,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for building or validating GeoParquet 1.1 release files."""
    args = parse_args(argv)
    if args.validate_only:
        try:
            from scripts.validate import validate_geoparquet_dir
        except ImportError:
            from validate import validate_geoparquet_dir
        errors: list[str] = []
        summary = validate_geoparquet_dir(
            args.output_dir,
            errors,
            version=args.version,
            require_all=not (args.skip_official or args.skip_lower or args.tier_filter or args.level_filter),
            check_expected_rows=True,
        )
        print(
            f"GeoParquet validation checked {summary['files_checked']} parquet files "
            f"({summary['total_rows']} total rows, {summary['checksums_checked']} checksums)."
        )
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        print("GEOPARQUET VALIDATION PASSED")
        return 0

    export_geoparquet_suite(
        processed_dir=args.processed_dir,
        catalog_path=args.catalog,
        official_gdb=args.official_gdb,
        lower_zip=args.lower_zip,
        kodepos_csv=args.kodepos_csv,
        output_dir=args.output_dir,
        version=args.version,
        tiers=args.tier_filter,
        levels=args.level_filter,
        skip_official=args.skip_official,
        skip_lower=args.skip_lower,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
