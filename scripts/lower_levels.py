#!/usr/bin/env python3
"""Download, process, package, and validate BIG level 04 (subdistricts) and 05 (villages)."""

from __future__ import annotations

import collections
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import zipfile

import geopandas as gpd
import shapely
from shapely.geometry import shape

DEFAULT_BIG_SERVICE_URL = "https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH"
DEFAULT_SUBDISTRICT_LAYER = "BATAS_KECAMATAN_AR"
DEFAULT_VILLAGE_LAYER = "BATAS_DESAKEL_AR"
DEFAULT_BATCH_SIZE = 250

UPPER_RELEASE_ASSETS = (
    "official_01-national_indonesia_merged.geojson.gz",
    "official_02-provinces_merged.geojson.gz",
    "official_02-provinces_split-by-province.zip",
    "official_02-provinces_split-with-districts.zip",
    "official_03-districts_merged.geojson.gz",
    "official_03-districts_split-by-district.zip",
    "official_all-levels_indonesia.gpkg.zip",
)

LOWER_RELEASE_ASSETS = (
    "official_04-subdistricts_merged.geojson.gz",
    "official_04-subdistricts_split-by-district.zip",
    "official_05-villages_merged.geojson.gz",
    "official_05-villages_split-by-district.zip",
    "high-detail_04-subdistricts_05-villages.zip",
    "simplified_04-subdistricts_05-villages.zip",
    "metadata_validation-reports.zip",
)

VILLAGE_PROPS = (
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
)


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    os.replace(tmp, path)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _clean_code(value: Any) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    return "" if s.lower() in {"none", "null", "nan"} else s


def _http_get_json(url: str, **params: Any) -> tuple[bytes, dict[str, Any]]:
    req = Request(
        f"{url}?{urlencode(params)}",
        headers={"User-Agent": "IndonesiaAdminBoundaries/ingest"},
    )
    with urlopen(req, timeout=65) as resp:
        raw = resp.read()
    data = json.loads(raw)
    if data.get("error"):
        raise ValueError(data["error"])
    return raw, data


def _validate_batch_payload(data: dict[str, Any], expected_ids: list[int]) -> list[str]:
    if data.get("type") != "FeatureCollection":
        raise ValueError("Expected GeoJSON FeatureCollection")
    props = [feat.get("properties") or {} for feat in data.get("features", [])]
    got_ids = sorted(int(p["OBJECTID"]) for p in props)
    if got_ids != expected_ids:
        raise ValueError(f"Returned OBJECTIDs mismatch: expected {len(expected_ids)}, got {len(got_ids)}")
    return sorted({str(p.get("METADATA")) for p in props if p.get("METADATA")})


def _fetch_batch(
    query_url: str,
    ids: list[int],
    out_path: Path,
    force: bool = False,
) -> dict[str, Any]:
    if out_path.exists() and not force:
        raw = out_path.read_bytes()
        try:
            editions = _validate_batch_payload(json.loads(raw), ids)
            return {
                "file": out_path.name,
                "first": ids[0],
                "last": ids[-1],
                "count": len(ids),
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "editions": editions,
            }
        except (ValueError, KeyError, TypeError) as error:
            print(f"Invalid cached batch {out_path.name} ({type(error).__name__}); re-fetching", file=sys.stderr, flush=True)

    def retrieve(batch: list[int]) -> tuple[bytes, dict[str, Any]]:
        try:
            raw, data = _http_get_json(
                query_url,
                objectIds=",".join(map(str, batch)),
                outFields="*",
                returnGeometry="true",
                outSR=4326,
                f="geojson",
            )
            _validate_batch_payload(data, batch)
            return raw, data
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if len(batch) > 4:
                mid = len(batch) // 2
                _, left = retrieve(batch[:mid])
                _, right = retrieve(batch[mid:])
                merged = {"type": "FeatureCollection", "features": left["features"] + right["features"]}
                return json.dumps(merged, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), merged
            for delay in (3, 8, 20, 45):
                time.sleep(delay)
                try:
                    raw, data = _http_get_json(
                        query_url,
                        objectIds=",".join(map(str, batch)),
                        outFields="*",
                        returnGeometry="true",
                        outSR=4326,
                        f="geojson",
                    )
                    _validate_batch_payload(data, batch)
                    return raw, data
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            raise RuntimeError(f"Failed downloading OBJECTIDs {batch[0]}-{batch[-1]} from {query_url}") from exc

    raw, data = retrieve(ids)
    editions = _validate_batch_payload(data, ids)
    _atomic_write_bytes(out_path, raw)
    return {
        "file": out_path.name,
        "first": ids[0],
        "last": ids[-1],
        "count": len(ids),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "editions": editions,
    }


def download_lower_level_layers(
    raw_dir: Path,
    service_url: str = DEFAULT_BIG_SERVICE_URL,
    batch_size: int = DEFAULT_BATCH_SIZE,
    workers: int = 3,
    force: bool = False,
) -> dict[str, Any]:
    """Download resumable BIG MapServer GeoJSON batches for subdistricts and villages."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[str, str, list[int], Path]] = []
    manifest_layers: dict[str, Any] = {}

    for layer_name in (DEFAULT_SUBDISTRICT_LAYER, DEFAULT_VILLAGE_LAYER):
        layer_dir = raw_dir / layer_name
        layer_dir.mkdir(parents=True, exist_ok=True)
        query_url = f"{service_url.rstrip('/')}/{layer_name}/MapServer/0/query"
        _, count_resp = _http_get_json(query_url, where="1=1", returnCountOnly="true", f="json")
        _, ids_resp = _http_get_json(query_url, where="1=1", returnIdsOnly="true", f="json")
        ids = sorted(int(i) for i in ids_resp["objectIds"])
        if len(set(ids)) != len(ids) or len(ids) != int(count_resp["count"]):
            raise RuntimeError(f"Inventory mismatch for {layer_name}: {len(ids)} IDs vs count={count_resp['count']}")
        _atomic_write_bytes(layer_dir / "object-ids.json", json.dumps(ids).encode("utf-8"))
        manifest_layers[layer_name] = {"query": query_url, "count": len(ids), "batches": []}
        for offset in range(0, len(ids), batch_size):
            batch = ids[offset : offset + batch_size]
            jobs.append((layer_name, query_url, batch, layer_dir / f"{offset:06d}.geojson"))
        print(f"{layer_name}: inventory verified ({len(ids)} features)", flush=True)

    failures: list[tuple[str, str, str]] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        future_map = {
            pool.submit(_fetch_batch, query_url, batch, path, force): (layer_name, path.name)
            for layer_name, query_url, batch, path in jobs
        }
        for idx, fut in enumerate(as_completed(future_map), 1):
            layer_name, fname = future_map[fut]
            try:
                manifest_layers[layer_name]["batches"].append(fut.result())
            except Exception as exc:
                failures.append((layer_name, fname, str(exc)))
                print(f"ERROR downloading {layer_name}/{fname}: {exc}", flush=True)
            if idx % 20 == 0 or idx == len(jobs):
                print(f"Lower-level batch progress: {idx}/{len(jobs)} (failures: {len(failures)})", flush=True)

    for layer in manifest_layers.values():
        layer["batches"].sort(key=lambda b: b["first"])

    manifest = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "complete": not failures,
        "failures": failures,
        "layers": manifest_layers,
    }
    _atomic_write_bytes(raw_dir / "source-manifest.json", (json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
    if failures:
        raise RuntimeError(f"Lower-level download incomplete ({len(failures)} failed batches).")
    return manifest


def _iter_geojson_features(layer_dir: Path):
    """Yield GeoJSON feature dicts from all batch files in a layer directory."""
    batch_files = sorted(
        p for p in layer_dir.glob("*.geojson") if p.name != "object-ids.json"
    )
    if not batch_files:
        raise FileNotFoundError(f"No .geojson batch files found in {layer_dir}")
    for path in batch_files:
        data = json.loads(path.read_bytes())
        for feat in data.get("features", []):
            yield feat


def load_upper_catalog_maps(catalog_path: Path) -> tuple[dict[str, str], dict[str, tuple[str, str]], dict[str, Any]]:
    """Load Kemendagri province/district code -> readable slug mappings from metadata/catalog.json."""
    upper = json.loads(catalog_path.read_bytes())
    prov_slug: dict[str, str] = {}
    for p in upper.get("provinces", []):
        code = _clean_code(p.get("KDPPUM"))
        if code:
            prov_slug[code] = Path(p["province_only_path"]).stem
    dist_slug: dict[str, tuple[str, str]] = {}
    for d in upper.get("districts", []):
        code = _clean_code(d.get("KDPKAB"))
        pcode = _clean_code(d.get("KDPPUM"))
        if code and pcode in prov_slug:
            dist_slug[code] = (prov_slug[pcode], Path(d["high_detail_path"]).stem)
    return prov_slug, dist_slug, upper


def region_key_for_feature(props: dict[str, Any]) -> str:
    kdpkab = _clean_code(props.get("KDPKAB"))
    if kdpkab:
        return kdpkab
    kdppum = _clean_code(props.get("KDPPUM"))
    return f"unassigned-{kdppum or '00'}"


def region_member_path(
    level_dir: str,
    region_code: str,
    prov_slug: dict[str, str],
    dist_slug: dict[str, tuple[str, str]],
) -> str:
    """Map a Kemendagri district code or unassigned-XX key to '<level_dir>/<Province>/<District>.geojson'."""
    if region_code in dist_slug:
        pslug, dslug = dist_slug[region_code]
        return f"{level_dir}/{pslug}/{dslug}.geojson"
    if region_code.startswith("unassigned-"):
        pcode = region_code.split("-", 1)[1]
        pslug = prov_slug.get(pcode, f"Province_{pcode}")
        return f"{level_dir}/{pslug}/_unassigned.geojson"
    if "." in region_code:
        pcode = region_code.split(".", 1)[0]
        pslug = prov_slug.get(pcode, f"Province_{pcode}")
        return f"{level_dir}/{pslug}/_unassigned_{region_code}.geojson"
    return f"{level_dir}/_unassigned/{region_code}.geojson"


def _package_official_layer(
    layer_dir: Path,
    level_dir: str,
    merged_out: Path,
    split_out: Path,
    prov_slug: dict[str, str],
    dist_slug: dict[str, tuple[str, str]],
) -> tuple[dict[str, str], int]:
    """Write full-resolution merged .geojson.gz and split-by-district .zip with readable paths."""
    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    total = 0

    merged_tmp = merged_out.with_suffix(merged_out.suffix + ".part")
    with gzip.open(merged_tmp, "wt", encoding="utf-8", compresslevel=6) as gz:
        gz.write('{"type":"FeatureCollection","features":[\n')
        first = True
        for feat in _iter_geojson_features(layer_dir):
            if not first:
                gz.write(",\n")
            first = False
            gz.write(json.dumps(feat, ensure_ascii=False, separators=(",", ":")))
            key = region_key_for_feature(feat.get("properties") or {})
            grouped[key].append(feat)
            total += 1
        gz.write("\n]}\n")
    os.replace(merged_tmp, merged_out)

    member_map: dict[str, str] = {}
    split_tmp = split_out.with_suffix(split_out.suffix + ".part")
    with zipfile.ZipFile(split_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for region_code in sorted(grouped):
            member = region_member_path(level_dir, region_code, prov_slug, dist_slug)
            fc = {"type": "FeatureCollection", "features": grouped[region_code]}
            zf.writestr(member, json.dumps(fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            member_map[region_code] = member
    os.replace(split_tmp, split_out)
    return member_map, total


def _build_web_tiers_for_region(
    region_code: str,
    raw_features: list[dict[str, Any]],
    detail_tol: float,
    simple_tol: float,
    precision: int,
) -> tuple[dict[str, dict[str, bytes]], dict[str, Any]]:
    """Build topology-clean high-detail and simplified GeoJSONs for one district's villages & subdistricts."""
    try:
        from scripts.ingest import _clean_coverage_component, _orient_ccw, _round_geom_2d, clean_geometry
    except ImportError:
        from ingest import _clean_coverage_component, _orient_ccw, _round_geom_2d, clean_geometry

    rows: list[dict[str, Any]] = []
    geoms: list[Any] = []
    dropped_uncoded = 0
    dropped_invalid = 0

    for feat in raw_features:
        props = feat.get("properties") or {}
        if not _clean_code(props.get("KDEPUM")):
            dropped_uncoded += 1
            continue
        geom_raw = feat.get("geometry")
        if geom_raw is None:
            dropped_invalid += 1
            continue
        geom = clean_geometry(shape(geom_raw), precision=precision)
        if geom is None or geom.is_empty:
            dropped_invalid += 1
            continue
        row = {k: props.get(k) for k in VILLAGE_PROPS if k in props}
        rows.append(row)
        geoms.append(_orient_ccw(_round_geom_2d(geom, precision)))

    if not rows:
        return {}, {
            "region": region_code,
            "raw_records": len(raw_features),
            "coded_villages": 0,
            "dropped_uncoded": dropped_uncoded,
            "dropped_invalid": dropped_invalid,
            "tiers": {},
        }

    # Ensure valid regional coverage before simplifying shared interior edges
    base_geoms = list(geoms)
    if len(base_geoms) > 1 and not shapely.coverage_is_valid(base_geoms):
        cleaned = _clean_coverage_component(base_geoms)
        cleaned = [_orient_ccw(_round_geom_2d(g, precision)) for g in cleaned]
        if all(g is not None and not g.is_empty and g.is_valid for g in cleaned):
            base_geoms = cleaned

    def _footprint(gs: list[Any]) -> Any:
        return shapely.coverage_union_all(gs) if shapely.coverage_is_valid(gs) else shapely.union_all(gs)

    reference = _footprint(base_geoms)
    tier_bytes: dict[str, dict[str, bytes]] = {}
    tier_qa: dict[str, Any] = {}

    for tier_name, tol in (("high-detail", detail_tol), ("simplified", simple_tol)):
        xy = list(base_geoms)
        used_fallback = False
        if len(xy) > 1 and tol > 0 and shapely.coverage_is_valid(xy):
            candidate = list(shapely.coverage_simplify(xy, tol, simplify_boundary=False))
            rounded = [_orient_ccw(_round_geom_2d(g, precision)) for g in candidate]
            if (
                all(g.is_valid and not g.is_empty for g in rounded)
                and shapely.coverage_is_valid(rounded)
                and shapely.coverage_union_all(rounded).equals(reference)
            ):
                xy = rounded
            else:
                used_fallback = True
        elif tol > 0 and len(xy) == 1:
            # Single-feature region keeps pinned perimeter
            used_fallback = False

        # Serialize villages GeoJSON
        vil_features = []
        for row, g in zip(rows, xy):
            vil_features.append({"type": "Feature", "properties": row, "geometry": shapely.geometry.mapping(g)})
        vil_fc = {"type": "FeatureCollection", "features": vil_features}
        tier_bytes[tier_name] = {
            "05-villages": json.dumps(vil_fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        }

        # Dissolve subdistricts (KDCPUM) from the same cleaned village coverage
        by_kec: dict[str, list[int]] = collections.defaultdict(list)
        for idx, row in enumerate(rows):
            kd = _clean_code(row.get("KDCPUM"))
            if kd:
                by_kec[kd].append(idx)

        kec_geoms: list[Any] = []
        kec_features = []
        for kd, indices in sorted(by_kec.items()):
            first_row = rows[indices[0]]
            kgeom = _orient_ccw(_round_geom_2d(_footprint([xy[i] for i in indices]), precision))
            kec_geoms.append(kgeom)
            kprops = {
                k: first_row.get(k)
                for k in ("KDPPUM", "KDPKAB", "WADMPR", "WADMKK", "WADMKC")
                if k in first_row
            }
            kprops["KDCPUM"] = kd
            kec_features.append({"type": "Feature", "properties": kprops, "geometry": shapely.geometry.mapping(kgeom)})

        if kec_features:
            kec_fc = {"type": "FeatureCollection", "features": kec_features}
            tier_bytes[tier_name]["04-subdistricts"] = json.dumps(
                kec_fc, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")

        tier_qa[tier_name] = {
            "villages": len(vil_features),
            "subdistricts": len(kec_features),
            "villages_coverage_valid": bool(shapely.coverage_is_valid(xy)) if len(xy) > 1 else True,
            "subdistricts_coverage_valid": bool(shapely.coverage_is_valid(kec_geoms)) if len(kec_geoms) > 1 else True,
            "used_unsimplified_fallback": used_fallback,
        }

    qa = {
        "region": region_code,
        "raw_records": len(raw_features),
        "coded_villages": len(rows),
        "dropped_uncoded": dropped_uncoded,
        "dropped_invalid": dropped_invalid,
        "tiers": tier_qa,
    }
    return tier_bytes, qa


def build_lower_levels_release(
    raw_dir: Path,
    dist_dir: Path,
    upper_catalog_path: Path,
    detail_tol: float = 2e-05,
    simple_tol: float = 0.001,
    precision: int = 6,
    workers: int = 4,
    release_tag: str = "v2026.06",
) -> dict[str, Any]:
    """Package levels 04 (subdistricts) & 05 (villages) into dist/ with unified catalog & SHA256SUMS.txt."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    prov_slug, dist_slug, upper_catalog = load_upper_catalog_maps(upper_catalog_path)

    sub_dir = raw_dir / DEFAULT_SUBDISTRICT_LAYER
    vil_dir = raw_dir / DEFAULT_VILLAGE_LAYER

    print("Packaging official full-resolution level 04 (subdistricts)...", flush=True)
    sub_map, sub_total = _package_official_layer(
        sub_dir,
        "04-subdistricts",
        dist_dir / "official_04-subdistricts_merged.geojson.gz",
        dist_dir / "official_04-subdistricts_split-by-district.zip",
        prov_slug,
        dist_slug,
    )

    print("Packaging official full-resolution level 05 (villages)...", flush=True)
    vil_map, vil_total = _package_official_layer(
        vil_dir,
        "05-villages",
        dist_dir / "official_05-villages_merged.geojson.gz",
        dist_dir / "official_05-villages_split-by-district.zip",
        prov_slug,
        dist_slug,
    )

    # Group raw village features by region for web-tier building
    print("Building topology-clean high-detail & simplified tiers for levels 04-05...", flush=True)
    vil_by_region: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for feat in _iter_geojson_features(vil_dir):
        vil_by_region[region_key_for_feature(feat.get("properties") or {})].append(feat)

    hd_zip_path = dist_dir / "high-detail_04-subdistricts_05-villages.zip"
    simp_zip_path = dist_dir / "simplified_04-subdistricts_05-villages.zip"
    meta_zip_path = dist_dir / "metadata_validation-reports.zip"

    hd_tmp = hd_zip_path.with_suffix(".zip.part")
    simp_tmp = simp_zip_path.with_suffix(".zip.part")
    meta_tmp = meta_zip_path.with_suffix(".zip.part")

    hd_map: dict[str, dict[str, str]] = {"04-subdistricts": {}, "05-villages": {}}
    simp_map: dict[str, dict[str, str]] = {"04-subdistricts": {}, "05-villages": {}}
    regional_qa: dict[str, Any] = {}
    coded_villages_total = 0

    with (
        zipfile.ZipFile(hd_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z_hd,
        zipfile.ZipFile(simp_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z_simp,
        zipfile.ZipFile(meta_tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z_meta,
    ):
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {
                pool.submit(_build_web_tiers_for_region, rcode, feats, detail_tol, simple_tol, precision): rcode
                for rcode, feats in sorted(vil_by_region.items())
            }
            for fut in as_completed(futs):
                rcode = futs[fut]
                tier_bytes, qa = fut.result()
                regional_qa[rcode] = qa
                coded_villages_total += qa["coded_villages"]
                z_meta.writestr(
                    f"validation/regions/{rcode}.json",
                    (json.dumps(qa, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
                )
                for level_dir in ("04-subdistricts", "05-villages"):
                    member = region_member_path(level_dir, rcode, prov_slug, dist_slug)
                    if level_dir in tier_bytes.get("high-detail", {}):
                        z_hd.writestr(member, tier_bytes["high-detail"][level_dir])
                        hd_map[level_dir][rcode] = member
                    if level_dir in tier_bytes.get("simplified", {}):
                        z_simp.writestr(member, tier_bytes["simplified"][level_dir])
                        simp_map[level_dir][rcode] = member

        summary_report = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "regions_processed": len(regional_qa),
            "official_subdistrict_records": sub_total,
            "official_village_records": vil_total,
            "coded_villages_in_web_tiers": coded_villages_total,
            "all_high_detail_villages_coverage_valid": all(
                q["tiers"].get("high-detail", {}).get("villages_coverage_valid", True)
                for q in regional_qa.values()
            ),
            "all_simplified_villages_coverage_valid": all(
                q["tiers"].get("simplified", {}).get("villages_coverage_valid", True)
                for q in regional_qa.values()
            ),
        }
        z_meta.writestr(
            "validation-report.json",
            (json.dumps(summary_report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        )
        manifest_path = raw_dir / "source-manifest.json"
        if manifest_path.is_file():
            z_meta.write(manifest_path, "source-manifest.json")

    os.replace(hd_tmp, hd_zip_path)
    os.replace(simp_tmp, simp_zip_path)
    os.replace(meta_tmp, meta_zip_path)

    # Write unified release catalog.json and SHA256SUMS.txt
    base_url = f"https://github.com/dmxsan/indonesia-admin-boundaries/releases/download/{release_tag}/"
    assets: dict[str, Any] = {}
    for name in UPPER_RELEASE_ASSETS + LOWER_RELEASE_ASSETS:
        p = dist_dir / name
        if p.is_file():
            assets[name] = {
                "size_bytes": p.stat().st_size,
                "sha256": _sha256_file(p),
                "download_url": base_url + name,
            }

    prov_by_code = {_clean_code(p.get("KDPPUM")): p for p in upper_catalog.get("provinces", [])}
    dist_by_code = {_clean_code(d.get("KDPKAB")): d for d in upper_catalog.get("districts", [])}

    regions: dict[str, Any] = {}
    all_codes = sorted(set(dist_by_code.keys()) | set(sub_map.keys()) | set(vil_map.keys()))
    for rcode in all_codes:
        d = dist_by_code.get(rcode)
        if d:
            pcode = _clean_code(d.get("KDPPUM"))
            pname = d.get("WADMPR")
            dname = d.get("WADMKK")
        else:
            pcode = rcode.split("-", 1)[1] if rcode.startswith("unassigned-") else rcode.split(".", 1)[0]
            pname = prov_by_code.get(pcode, {}).get("WADMPR")
            dname = None

        levels: dict[str, Any] = {}
        if d:
            levels["03-districts"] = {
                "official": {
                    "archive": "official_03-districts_split-by-district.zip",
                    "member": f"03-districts/{Path(d['high_detail_path']).name}",
                },
                "high_detail_repo_path": d["high_detail_path"],
            }
        if rcode in sub_map or rcode in hd_map["04-subdistricts"]:
            l4: dict[str, Any] = {}
            if rcode in sub_map:
                l4["official"] = {
                    "archive": "official_04-subdistricts_split-by-district.zip",
                    "member": sub_map[rcode],
                }
            if rcode in hd_map["04-subdistricts"]:
                l4["high_detail"] = {
                    "archive": "high-detail_04-subdistricts_05-villages.zip",
                    "member": hd_map["04-subdistricts"][rcode],
                }
            if rcode in simp_map["04-subdistricts"]:
                l4["simplified"] = {
                    "archive": "simplified_04-subdistricts_05-villages.zip",
                    "member": simp_map["04-subdistricts"][rcode],
                }
            levels["04-subdistricts"] = l4

        if rcode in vil_map or rcode in hd_map["05-villages"]:
            l5: dict[str, Any] = {}
            if rcode in vil_map:
                l5["official"] = {
                    "archive": "official_05-villages_split-by-district.zip",
                    "member": vil_map[rcode],
                }
            if rcode in hd_map["05-villages"]:
                l5["high_detail"] = {
                    "archive": "high-detail_04-subdistricts_05-villages.zip",
                    "member": hd_map["05-villages"][rcode],
                }
            if rcode in simp_map["05-villages"]:
                l5["simplified"] = {
                    "archive": "simplified_04-subdistricts_05-villages.zip",
                    "member": simp_map["05-villages"][rcode],
                }
            levels["05-villages"] = l5

        regions[rcode] = {
            "code": rcode,
            "name": dname,
            "province_code": pcode,
            "province_name": pname,
            "levels": levels,
        }

    release_catalog = {
        "release_tag": release_tag,
        "edition": upper_catalog.get("edition"),
        "crs": "EPSG:4326",
        "download_base_url": base_url,
        "checksums_url": base_url + "SHA256SUMS.txt",
        "processing": {
            "coordinate_precision": precision,
            "high_detail_tolerance_degrees": detail_tol,
            "simplified_tolerance_degrees": simple_tol,
        },
        "assets": assets,
        "provinces": upper_catalog.get("provinces", []),
        "regions_by_kemendagri_code": regions,
    }
    catalog_out = dist_dir / "catalog.json"
    _atomic_write_bytes(catalog_out, (json.dumps(release_catalog, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    checksum_map = {name: info["sha256"] for name, info in assets.items()}
    checksum_map["catalog.json"] = _sha256_file(catalog_out)
    sums_text = "\n".join(f"{checksum_map[name]}  {name}" for name in sorted(checksum_map)) + "\n"
    _atomic_write_bytes(dist_dir / "SHA256SUMS.txt", sums_text.encode("utf-8"))

    print(
        f"Lower-level release complete: {sub_total} subdistricts, {vil_total} villages "
        f"({coded_villages_total} coded in web tiers), {len(checksum_map)} checksummed assets in {dist_dir}.",
        flush=True,
    )
    return summary_report


def validate_lower_levels_dist(dist_dir: Path, errors: list[str]) -> dict[str, Any]:
    """Validate lower-level release archives, SHA256SUMS.txt, catalog.json, and web-tier GeoJSONs."""
    try:
        from scripts.validate import _check_coords_2d_wgs84, check_coverage
    except ImportError:
        from validate import _check_coords_2d_wgs84, check_coverage

    summary = {"assets_checked": 0, "web_files_checked": 0}
    if not dist_dir.is_dir():
        errors.append(f"Lower-levels dist directory does not exist: {dist_dir}")
        return summary

    required = list(LOWER_RELEASE_ASSETS) + ["catalog.json", "SHA256SUMS.txt"]
    for name in required:
        if not (dist_dir / name).is_file():
            errors.append(f"Missing required lower-level release asset: {dist_dir / name}")

    sums_path = dist_dir / "SHA256SUMS.txt"
    if sums_path.is_file():
        sums: dict[str, str] = {}
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                errors.append(f"Malformed SHA256SUMS.txt line: {line!r}")
                continue
            digest, fname = parts[0].strip(), parts[1].strip()
            sums[fname] = digest
            fpath = dist_dir / fname
            if not fpath.is_file():
                errors.append(f"SHA256SUMS.txt references missing file: {fname}")
                continue
            actual = _sha256_file(fpath)
            if actual != digest:
                errors.append(f"SHA-256 mismatch for {fname}: expected {digest}, got {actual}")
            summary["assets_checked"] += 1

        for name in list(LOWER_RELEASE_ASSETS) + ["catalog.json"]:
            if name not in sums:
                errors.append(f"SHA256SUMS.txt is missing entry for {name}")

    cat_path = dist_dir / "catalog.json"
    if cat_path.is_file():
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Invalid release catalog.json: {exc}")
            return summary

        # Verify every archive member referenced in catalog.json exists in its ZIP
        zip_members: dict[str, set[str]] = {}
        for zname in (
            "official_04-subdistricts_split-by-district.zip",
            "official_05-villages_split-by-district.zip",
            "high-detail_04-subdistricts_05-villages.zip",
            "simplified_04-subdistricts_05-villages.zip",
        ):
            zp = dist_dir / zname
            if zp.is_file():
                with zipfile.ZipFile(zp, "r") as zf:
                    zip_members[zname] = set(zf.namelist())

        for rcode, rinfo in cat.get("regions_by_kemendagri_code", {}).items():
            for lvl_name in ("04-subdistricts", "05-villages"):
                lvl = rinfo.get("levels", {}).get(lvl_name, {})
                for tier_key in ("official", "high_detail", "simplified"):
                    ref = lvl.get(tier_key)
                    if not ref:
                        continue
                    arc = ref.get("archive")
                    mem = ref.get("member")
                    if arc in zip_members and mem not in zip_members[arc]:
                        errors.append(f"catalog.json {rcode} {lvl_name}.{tier_key}: missing member {arc}!{mem}")

    # Validate web-tier GeoJSON members (RFC 7946, 2D WGS84, geometry validity, regional coverage)
    for zname in ("high-detail_04-subdistricts_05-villages.zip", "simplified_04-subdistricts_05-villages.zip"):
        zp = dist_dir / zname
        if not zp.is_file():
            continue
        with zipfile.ZipFile(zp, "r") as zf:
            for member in sorted(zf.namelist()):
                if not member.endswith(".geojson"):
                    continue
                label = f"{zname}!{member}"
                try:
                    data = json.loads(zf.read(member))
                except Exception as exc:
                    errors.append(f"{label}: invalid JSON ({exc})")
                    continue
                if data.get("type") != "FeatureCollection":
                    errors.append(f"{label}: expected FeatureCollection")
                    continue
                if "crs" in data:
                    errors.append(f"{label}: legacy 'crs' key is forbidden under RFC 7946")
                feats = data.get("features") or []
                if not feats:
                    errors.append(f"{label}: empty features list")
                    continue
                geoms = []
                labels = []
                for idx, feat in enumerate(feats):
                    geom_dict = feat.get("geometry")
                    if not isinstance(geom_dict, dict):
                        errors.append(f"{label} feature #{idx}: missing geometry")
                        continue
                    _check_coords_2d_wgs84(geom_dict.get("coordinates"), f"{label}#{idx}", errors)
                    g = shape(geom_dict)
                    if g.is_empty or not g.is_valid:
                        errors.append(f"{label} feature #{idx}: invalid or empty geometry")
                    else:
                        geoms.append(g)
                        labels.append(str(idx))
                check_coverage(geoms, labels, label, errors)
                summary["web_files_checked"] += 1

    return summary
