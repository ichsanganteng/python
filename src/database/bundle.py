"""Distribusi database antar anggota tim: bundel ZIP berisi snapshot SQLite + manifest (checksum, skema, jumlah).

Source code dibagikan lewat Git tanpa database besar (.gitignore mengecualikan data/*.db). Database
dibagikan terpisah sebagai bundel; penerima memverifikasi checksum dan kompatibilitas skema sebelum
menggabungkan (merge, tanpa menimpa data lokal yang lebih baru) atau mengganti database lokal (replace, setelah backup).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import PROJECT_ROOT, get_path, load_settings
from src.database.maintenance import backup_sqlite, schema_fingerprint, table_counts

BUNDLE_VERSION = 1
KINDS = {"products": "products_database", "jobs": "database"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_schema(kind: str) -> dict[str, list[str]]:
    """Kolom yang diharapkan dari file skema proyek (database/products.sql atau src/database/schema.sql)."""
    with tempfile.TemporaryDirectory(prefix="voicejob-schema-") as temp_dir:
        path = Path(temp_dir) / "schema.db"
        with closing(sqlite3.connect(path)) as conn:
            if kind == "products":
                conn.executescript((PROJECT_ROOT / "database" / "products.sql").read_text(encoding="utf-8"))
            else:
                conn.executescript((PROJECT_ROOT / "src" / "database" / "schema.sql").read_text(encoding="utf-8"))
        return schema_fingerprint(path)


def schema_compatible(bundle_schema: dict[str, list[str]], kind: str) -> tuple[bool, list[str]]:
    expected = expected_schema(kind)
    main_table = "products" if kind == "products" else "jobs"
    problems: list[str] = []
    if main_table not in bundle_schema:
        return False, [f"tabel {main_table} tidak ada dalam bundel"]
    missing = [c for c in expected[main_table] if c not in bundle_schema[main_table]]
    if missing:
        problems.append(f"kolom {main_table} hilang: {missing}")
    return not problems, problems


def export_bundle(kind: str, out_dir: Path | None = None, db_path: Path | None = None, note: str = "") -> Path:
    if kind not in KINDS:
        raise ValueError("kind harus 'products' atau 'jobs'")
    source = Path(db_path or get_path(KINDS[kind]))
    if not source.is_file():
        raise FileNotFoundError(f"Database tidak ditemukan: {source}")
    out_dir = Path(out_dir or (PROJECT_ROOT / "dist"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with tempfile.TemporaryDirectory(prefix="voicejob-bundle-") as temp_dir:
        snapshot = Path(temp_dir) / f"{kind}.db"
        with closing(sqlite3.connect(f"file:{source.resolve().as_posix()}?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(snapshot)) as dst:
            src.backup(dst)
            dst.execute("VACUUM")
        manifest = {
            "bundle_version": BUNDLE_VERSION, "kind": kind, "created_at": datetime.now().isoformat(timespec="seconds"),
            "app_version": load_settings().get("app", {}).get("version"), "database_file": snapshot.name,
            "sha256": _sha256(snapshot), "size_bytes": snapshot.stat().st_size, "tables": table_counts(snapshot),
            "schema": schema_fingerprint(snapshot), "note": note,
        }
        bundle = out_dir / f"voicejob_{kind}_{stamp}.zip"
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(snapshot, snapshot.name)
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return bundle


def inspect_bundle(bundle: Path) -> dict[str, Any]:
    bundle = Path(bundle)
    with zipfile.ZipFile(bundle) as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        with tempfile.TemporaryDirectory(prefix="voicejob-bundle-") as temp_dir:
            extracted = Path(zf.extract(manifest["database_file"], temp_dir))
            checksum_ok = _sha256(extracted) == manifest.get("sha256")
            with closing(sqlite3.connect(extracted)) as conn:
                integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    compatible, problems = schema_compatible(manifest.get("schema", {}), manifest.get("kind", "products"))
    return {"bundle": str(bundle), "manifest": manifest, "checksum_ok": checksum_ok, "integrity": integrity,
            "schema_compatible": compatible, "schema_problems": problems}


def import_bundle(bundle: Path, *, mode: str = "merge", target_db: Path | None = None, backup_dir: Path | None = None,
                  force: bool = False) -> dict[str, Any]:
    info = inspect_bundle(bundle)
    if not info["checksum_ok"]:
        raise ValueError("Checksum bundel tidak cocok; file rusak atau diubah.")
    if info["integrity"] != "ok":
        raise ValueError(f"Database dalam bundel rusak (integrity_check = {info['integrity']}).")
    if not info["schema_compatible"] and not force:
        raise ValueError("Skema bundel tidak kompatibel: " + "; ".join(info["schema_problems"]) + " (pakai --force untuk memaksa)")
    kind = info["manifest"]["kind"]
    target = Path(target_db or get_path(KINDS[kind]))
    result: dict[str, Any] = {"kind": kind, "mode": mode, "target": str(target), "backup": None}
    if target.is_file():
        result["backup"] = str(backup_sqlite(target, backup_dir, prefix=f"{target.stem}_before_bundle"))
    with zipfile.ZipFile(bundle) as zf, tempfile.TemporaryDirectory(prefix="voicejob-bundle-") as temp_dir:
        extracted = Path(zf.extract(info["manifest"]["database_file"], temp_dir))
        if mode == "replace":
            target.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(extracted)) as src, closing(sqlite3.connect(target)) as dst:
                src.backup(dst)
            result["tables"] = table_counts(target)
            return result
        if mode != "merge":
            raise ValueError("mode harus 'merge' atau 'replace'")
        if kind == "products":
            from src.products.importer import import_snapshot

            imported = import_snapshot(extracted, target, backup_dir=backup_dir or get_path("backup_dir"))
            result.update({"read": imported.read, "inserted": imported.inserted, "updated": imported.updated,
                           "unchanged": imported.unchanged, "duplicate_url": imported.duplicate_url,
                           "rejected": imported.rejected})
        else:
            from src.database.repository import Repository

            repo = Repository(db_path=target)
            with closing(sqlite3.connect(extracted)) as src:
                src.row_factory = sqlite3.Row
                for row in src.execute("SELECT * FROM job_sources"):
                    repo.register_source(row["source_code"], row["source_name"], row["base_url"], notes=row["notes"])
                rows = [dict(r) for r in src.execute("SELECT * FROM jobs")]
            existing = repo.existing_job_urls([r["job_url"] for r in rows])
            written = repo.upsert_jobs(rows, data_mode="offline")
            result.update({"read": len(rows), "updated": sum(1 for r in rows if r["job_url"] in existing)})
            result["inserted"] = written - result["updated"]
        result["tables"] = table_counts(target)
    return result


def copy_bundle_to(bundle: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    return Path(shutil.copy2(bundle, destination / Path(bundle).name))
