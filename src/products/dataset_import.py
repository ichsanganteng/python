"""Impor dataset produk anggota tim (CSV/XLSX/JSON/JSONL) ke katalog SQLite melalui importer yang sudah ada.

Dua fase:
1. ``prepare_products()`` : baca file -> validasi baris (nama, URL http(s), harga numerik positif, mata uang 3 huruf,
                            waktu ISO) -> pemetaan kategori -> dedup URL dalam file -> cek identitas/URL
                            yang sudah ada di katalog. Tidak menulis apa pun.
2. ``commit_products()``  : snapshot SQLite sementara -> import_snapshot() (backup otomatis, normalisasi, dedup identitas +
                            URL kanonis, upsert dalam satu transaksi BEGIN IMMEDIATE, tidak menimpa data lebih baru)
                            -> catat riwayat impor -> laporan JSON.
``import_products()`` menggabungkan keduanya untuk CLI (``--dry-run`` = hanya fase 1).
"""
from __future__ import annotations

import json
import re
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import get_path
from src.products.categories import CategoryConfig, load_categories
from src.products.classification import map_product_category
from src.products.importer import import_snapshot
from src.products.normalization import canonical_url, normalize_product, parse_price_text, product_listing_url, web_url
from src.products.repository import open_readonly
from src.utils.datasets import read_tabular
from src.utils.time_utils import iso_now

REQUIRED_COLUMNS = ("product_name", "product_url")
OPTIONAL_COLUMNS = ("source_id", "source_product_id", "marketplace", "category", "brand", "price", "currency",
                    "description", "specifications", "image_url", "scraped_at", "product_id", "subcategory",
                    "seller_name", "keyword_used", "attributes")
SOURCE_CODE_PATTERN = re.compile(r"^[a-z0-9_ .-]{2,40}$")
STAGING_COLUMNS = ("source_id", "source_product_id", "product_name", "marketplace", "category", "subcategory",
                   "brand", "price", "currency", "description", "specifications", "attributes", "product_url",
                   "normalized_url", "image_url", "scraped_at", "product_id", "seller_name", "keyword_used",
                   "mapped_category", "mapping_reason", "raw_record")
MAX_ROWS_DEFAULT = 100_000
PREVIEW_COLUMNS = ("product_name", "brand", "price", "currency", "marketplace", "seller_name", "keyword_used",
                   "source_id", "source_product_id", "product_url", "scraped_at")
NEGATIVE_PRICE = re.compile(r"^\s*(?:(?:Rp\.?|[A-Z]{3}|[$€£])\s*)?[-−]\s*\d", re.I)
PRODUCT_FIELDS = {
    "product_name": ("name", "title"),
    "product_url": ("url", "link"),
    "seller_name": ("seller", "shop_name", "store_name"),
    "marketplace": ("source_website",),
    "source_category": ("category", "category_name"),
    "source_subcategory": ("subcategory", "sub_category", "subcategory_name"),
    "keyword_used": ("keyword", "search_keyword"),
}


def _field(row: dict[str, Any], field: str) -> Any:
    return next((row[key] for key in (field, *PRODUCT_FIELDS.get(field, ()))
                 if row.get(key) not in (None, "")), None)


@dataclass
class ProductImportPlan:
    file: str
    source: str
    started_at: str
    read: int = 0
    valid: int = 0
    invalid: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    invalid_reasons: dict[str, int] = field(default_factory=dict)
    duplicates_in_file: int = 0
    staged: list[dict[str, Any]] = field(default_factory=list)
    predicted_categories: dict[str, int] = field(default_factory=dict)
    unmapped_sources: dict[tuple[str, str], int] = field(default_factory=dict)
    existing_identities: set[tuple[str, str]] = field(default_factory=set)
    existing_urls: dict[str, tuple[str, str]] = field(default_factory=dict)
    existing_categories: dict[tuple[str, str], str | None] = field(default_factory=dict)
    config: CategoryConfig = field(default_factory=load_categories, repr=False)

    @property
    def unmapped(self) -> int:
        return self.predicted_categories.get("tanpa_kategori", 0)

    def unmapped_rows(self) -> list[dict]:
        return [{"source_category": category, "source_subcategory": subcategory, "rows": count}
                for (category, subcategory), count in sorted(self.unmapped_sources.items(), key=lambda entry: -entry[1])]

    @property
    def will_insert(self) -> int:
        return sum(1 for r in self.staged if (r["source_id"], r["source_product_id"]) not in self.existing_identities
                   and canonical_url(r["product_url"]) not in self.existing_urls)

    @property
    def will_update(self) -> int:
        return len(self.existing_identities) - sum(
            (r["source_id"], r["source_product_id"]) in self.existing_identities and self._url_conflict(r)
            for r in self.staged
        )

    @property
    def url_conflicts(self) -> int:
        return sum(self._url_conflict(record) for record in self.staged)

    def _url_conflict(self, record: dict[str, Any]) -> bool:
        owner = self.existing_urls.get(canonical_url(record["product_url"]))
        return owner is not None and owner != (record["source_id"], record["source_product_id"])

    def preview_rows(self, limit: int = 50, *, unmapped_only: bool = False) -> list[dict[str, Any]]:
        rows = []
        for record in self.staged:
            if len(rows) >= limit:
                break
            category = record["mapped_category"]
            if unmapped_only and category is not None:
                continue
            row = {col: record.get(col) for col in PREVIEW_COLUMNS}
            row.update(source_category=record["category"], source_subcategory=record["subcategory"],
                       mapping_path=self.config.path_label(category), mapping_reason=record["mapping_reason"])
            row["predicted_category"] = category or "tanpa_kategori"
            identity = record["source_id"], record["source_product_id"]
            if self._url_conflict(record):
                row["status"] = "URL milik produk lain"
            elif identity in self.existing_identities:
                row["status"] = "identitas sudah ada"
                row["stored_category"] = self.existing_categories[identity] or "tanpa_kategori"
            else:
                row["status"] = "baru"
            rows.append(row)
        return rows


@dataclass
class ProductImportReport:
    file: str
    source: str
    dry_run: bool
    started_at: str
    finished_at: str = ""
    read: int = 0
    valid: int = 0
    invalid: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    invalid_reasons: dict[str, int] = field(default_factory=dict)
    duplicates_in_file: int = 0
    predicted_categories: dict[str, int] = field(default_factory=dict)
    unmapped: int = 0
    unmapped_sources: list[dict] = field(default_factory=list)
    preview: list[dict] = field(default_factory=list)
    unmapped_preview: list[dict] = field(default_factory=list)
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicate_url: int = 0
    rejected_by_normalizer: int = 0
    skipped_existing: int = 0
    without_category: int = 0
    total_products_after: int | None = None
    backup: str | None = None
    report_path: str | None = None
    status: str = "dry_run"
    error_message: str | None = None
    history_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _specifications(value: Any) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    text = str(value).strip()
    if text.startswith("{") or text.startswith("["):
        try:
            json.loads(text)
            return text
        except json.JSONDecodeError:
            pass
    pairs: dict[str, str] = {}
    for part in re.split(r"[;\n]", text):
        if not part.strip():
            continue
        key, _, item = part.partition(":")
        key, item = key.strip(), item.strip()
        if not key or not item or key in pairs:
            return text
        pairs[key] = item
    return json.dumps(pairs, ensure_ascii=False) if pairs else text


def validate_product_row(row: dict[str, Any], default_source: str, *,
                         config: CategoryConfig | None = None) -> tuple[dict[str, Any] | None, list[str]]:
    """Kembalikan (baris siap staging, daftar masalah). Baris bermasalah tidak diimpor."""
    issues: list[str] = []
    name = str(_field(row, "product_name") or "").strip()
    if len(name) < 3:
        issues.append("product_name kosong/terlalu pendek")
    url = web_url(_field(row, "product_url"))
    if url is None or product_listing_url(url) is None:
        issues.append("product_url harus berupa URL http(s) ke listing produk asli")
    price_raw = row.get("price")
    price = None
    if price_raw not in (None, ""):
        price = parse_price_text(price_raw)
        if price is None or NEGATIVE_PRICE.match(str(price_raw)):
            issues.append("price tidak dapat dibaca sebagai angka positif")
    currency = str(row.get("currency") or ("IDR" if price is not None else "")).strip().upper() or None
    if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
        issues.append("currency harus kode 3 huruf (IDR, USD, ...)")
    config = config or load_categories()
    category_in = str(_field(row, "source_category") or "").strip() or None
    subcategory_in = str(_field(row, "source_subcategory") or "").strip() or None
    mapping = map_product_category(
        {**row, "product_name": name, "source_category": category_in, "source_subcategory": subcategory_in,
         "keyword_used": _field(row, "keyword_used")}, config=config,
    )
    if category_in and not config.known_source(category_in) and not (
        (subcategory_in and config.known_source(subcategory_in))
        or (mapping.code and not config.categories[mapping.code].legacy)
    ):
        issues.append(f"category '{category_in}' tidak dikenal. Periksa label sumber atau tambahkan alias di Admin Data.")
    scraped_at = str(row.get("scraped_at") or "").strip() or None
    if scraped_at:
        try:
            datetime.fromisoformat(scraped_at.replace("Z", "+00:00"))
        except ValueError:
            issues.append("scraped_at harus format ISO 8601 (contoh 2026-12-20T10:00:00+07:00)")
    image = web_url(row.get("image_url"))
    if row.get("image_url") not in (None, "") and image is None:
        issues.append("image_url bukan URL http(s) yang valid")
    source = str(row.get("source_id") or default_source).strip().lower()
    if not SOURCE_CODE_PATTERN.fullmatch(source):
        issues.append("source_id tidak valid (huruf kecil/angka/garis bawah, 2–40 karakter)")
    if issues:
        return None, issues
    staged = {
        "source_id": source,
        "source_product_id": next((str(row[key]).strip() for key in ("source_product_id", "product_id")
                                   if row.get(key) is not None and str(row[key]).strip()), None) or canonical_url(url),
        "product_name": name,
        "marketplace": str(_field(row, "marketplace") or "").strip() or source,
        "category": category_in,
        "subcategory": subcategory_in,
        "mapped_category": mapping.code,
        "mapping_reason": mapping.reason,
        "brand": str(row.get("brand") or "").strip() or None,
        "price": price,
        "currency": currency,
        "description": str(row.get("description") or "").strip() or None,
        "specifications": _specifications(row.get("specifications")),
        "attributes": _specifications(row.get("attributes")),
        "product_url": url,
        "normalized_url": None,
        "image_url": image,
        "scraped_at": scraped_at,
        "product_id": row.get("product_id"),
        "seller_name": str(_field(row, "seller_name") or "").strip() or None,
        "keyword_used": str(_field(row, "keyword_used") or "").strip() or None,
        "raw_record": json.dumps(row, ensure_ascii=False, default=str),
    }
    if normalize_product(staged, preclassified=True) is None:
        return None, ["product_url atau source_id memakai data contoh; sertakan URL produk dan sumber asli."]
    return staged, []


def stage_snapshot(rows: list[dict[str, Any]], path: Path) -> Path:
    with closing(sqlite3.connect(path)) as staging, staging:
        staging.execute(f"CREATE TABLE products ({', '.join(f'{c} TEXT' if c != 'price' else 'price REAL' for c in STAGING_COLUMNS)})")
        staging.executemany(
            f"INSERT INTO products VALUES ({', '.join('?' for _ in STAGING_COLUMNS)})",
            [tuple(row[c] for c in STAGING_COLUMNS) for row in rows],
        )
    return path


def _check_source(source: str) -> str:
    source = source.strip().lower()
    if not SOURCE_CODE_PATTERN.fullmatch(source):
        raise ValueError("Kode sumber harus huruf kecil/angka/garis bawah, 2–40 karakter, mis. 'tokopedia' atau 'toko_kampus'.")
    return source


def _existing_keys(target: Path, staged: list[dict[str, Any]]) -> tuple[
    dict[tuple[str, str], str | None], dict[str, tuple[str, str]]
]:
    if not target.is_file() or not staged:
        return {}, {}
    identities, urls = {}, {}
    with closing(open_readonly(target)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'products'").fetchone():
            return {}, {}
        for start in range(0, len(staged), 400):
            chunk = staged[start:start + 400]
            marks = ",".join("(?, ?)" for _ in chunk)
            params = [v for r in chunk for v in (r["source_id"], r["source_product_id"])]
            identities.update(((r[0], r[1]), r[2]) for r in conn.execute(
                f"SELECT source_id, source_product_id, category FROM products "
                f"WHERE (source_id, source_product_id) IN (VALUES {marks})", params))
            canon = [canonical_url(r["product_url"]) for r in chunk]
            urls.update((r[0], (r[1], r[2])) for r in conn.execute(
                f"SELECT canonical_url, source_id, source_product_id FROM products "
                f"WHERE canonical_url IN ({','.join('?' for _ in canon)})", canon))
    return identities, urls


def prepare_products(path: Path, *, source: str, target_db: Path | None = None,
                     max_rows: int = MAX_ROWS_DEFAULT) -> ProductImportPlan:
    """Fase 1: baca, validasi, dedup dalam file, prediksi kategori, cek katalog. Tidak menulis apa pun."""
    source = _check_source(source)
    plan = ProductImportPlan(file=str(path), source=source, started_at=iso_now())
    rows = read_tabular(Path(path), max_rows=max_rows)
    plan.read = len(rows)
    if not rows:
        raise ValueError("File kosong: tidak ada baris data setelah header.")
    columns = set().union(*(row.keys() for row in rows))
    missing = [c for c in REQUIRED_COLUMNS if not columns.intersection((c, *PRODUCT_FIELDS[c]))]
    if missing:
        raise ValueError(f"Kolom wajib tidak ada: {missing}. Kolom tersedia: {sorted(rows[0])}. Lihat docs/PRODUCT_DATA_SCHEMA.md.")
    seen_urls: dict[str, int] = {}
    seen_ids: dict[tuple[str, str], int] = {}
    for index, row in enumerate(rows, start=2):
        item, issues = validate_product_row(row, source, config=plan.config)
        if item is None:
            source_pair = _field(row, "source_category"), _field(row, "source_subcategory")
            plan.invalid.append({"row": index, "product_name": _field(row, "product_name"), "product_url": _field(row, "product_url"),
                                 "source_category": source_pair[0], "source_subcategory": source_pair[1],
                                 "reasons": issues})
            if any(issue.startswith("category ") for issue in issues):
                source_pair = tuple(str(value or "") for value in source_pair)
                plan.unmapped_sources[source_pair] = plan.unmapped_sources.get(source_pair, 0) + 1
            for issue in issues:
                plan.invalid_reasons[issue] = plan.invalid_reasons.get(issue, 0) + 1
            continue
        key = canonical_url(item["product_url"])
        identity = item["source_id"], item["source_product_id"]
        reasons = []
        if key in seen_urls:
            reasons.append(f"URL produk sama dengan baris {seen_urls[key]}.")
        if identity in seen_ids:
            reasons.append(f"ID produk untuk sumber {identity[0]} sama dengan baris {seen_ids[identity]}.")
        if reasons:
            plan.duplicates_in_file += 1
            plan.issues.append({"row": index, "reasons": reasons})
            continue
        seen_urls[key] = index
        seen_ids[identity] = index
        predicted = item["mapped_category"] or "tanpa_kategori"
        plan.predicted_categories[predicted] = plan.predicted_categories.get(predicted, 0) + 1
        if item["mapped_category"] is None:
            source_pair = item["category"] or "", item["subcategory"] or ""
            plan.unmapped_sources[source_pair] = plan.unmapped_sources.get(source_pair, 0) + 1
        plan.staged.append(item)
    plan.valid = len(plan.staged)
    target = Path(target_db or get_path("products_database"))
    plan.existing_categories, plan.existing_urls = _existing_keys(target, plan.staged)
    plan.existing_identities = set(plan.existing_categories)
    return plan


def _report_from_plan(plan: ProductImportPlan, dry_run: bool) -> ProductImportReport:
    return ProductImportReport(file=plan.file, source=plan.source, dry_run=dry_run, started_at=plan.started_at, read=plan.read,
                               valid=plan.valid, invalid=plan.invalid, invalid_reasons=plan.invalid_reasons,
                               duplicates_in_file=plan.duplicates_in_file, predicted_categories=plan.predicted_categories,
                               issues=plan.issues, unmapped=plan.unmapped, unmapped_sources=plan.unmapped_rows(),
                               preview=plan.preview_rows(), unmapped_preview=plan.preview_rows(unmapped_only=True))


def _record_history(history_repo, report: ProductImportReport, channel: str) -> None:
    if history_repo is None:
        return
    try:
        report.history_id = history_repo.insert_import_history(
            data_type="products", file_name=Path(report.file).name, source_code=report.source, channel=channel,
            rows_read=report.read, rows_valid=report.valid, rows_invalid=len(report.invalid),
            rows_duplicate=report.duplicates_in_file + report.duplicate_url + report.skipped_existing + report.unchanged + report.updated,
            inserted=report.inserted, updated=report.updated, unchanged=report.unchanged,
            skipped=report.duplicates_in_file + report.duplicate_url + report.skipped_existing + report.unchanged,
            failed=len(report.invalid) + report.rejected_by_normalizer if report.status != "failed" else report.read - report.duplicates_in_file,
            status=report.status, backup_path=report.backup,
            report_path=report.report_path, message=report.error_message)
    except Exception:
        pass


def commit_products(plan: ProductImportPlan, *, target_db: Path | None = None, report_dir: Path | None = None,
                    backup_dir: Path | None = None, history_repo=None, channel: str = "cli",
                    update_existing: bool = True) -> ProductImportReport:
    """Fase 2: snapshot -> import_snapshot (backup + transaksi tunggal) -> riwayat -> laporan."""
    report = _report_from_plan(plan, dry_run=False)
    target = Path(target_db or get_path("products_database"))
    if not plan.staged:
        report.status, report.error_message = "failed", "Tidak ada baris valid yang dapat diimpor."
        report.finished_at = iso_now()
        report.report_path = _write_report(report, report_dir)
        _record_history(history_repo, report, channel)
        return report
    try:
        if plan.config != load_categories():
            raise ValueError("Taxonomy berubah setelah preview. Periksa ulang file sebelum impor.")
        with tempfile.TemporaryDirectory(prefix="voicejob-product-import-") as temp_dir:
            snapshot = stage_snapshot(plan.staged, Path(temp_dir) / "staged_products.db")
            result = import_snapshot(snapshot, target, backup_dir=backup_dir or get_path("backup_dir"),
                                     update_existing=update_existing, preclassified=True)
        report.inserted, report.updated, report.unchanged = result.inserted, result.updated, result.unchanged
        report.duplicate_url, report.rejected_by_normalizer = result.duplicate_url, result.rejected
        report.without_category = result.without_category
        report.skipped_existing = result.skipped_existing
        report.backup = str(result.backup) if result.backup else None
        report.total_products_after = result.total
        report.status = "success" if not (plan.invalid or result.rejected) else "partial"
    except Exception as exc:  # import_snapshot bersifat atomik: tidak ada baris setengah tertulis
        report.status, report.error_message = "failed", f"{exc.__class__.__name__}: {exc}"
    report.finished_at = iso_now()
    try:
        report.report_path = _write_report(report, report_dir)
    except OSError as exc:
        report.error_message = f"{report.error_message or ''} Laporan JSON gagal ditulis: {exc}".strip()
    _record_history(history_repo, report, channel)
    return report


def import_products(path: Path, *, source: str, target_db: Path | None = None, dry_run: bool = False,
                    report_dir: Path | None = None, backup_dir: Path | None = None, history_repo=None,
                    channel: str = "cli") -> ProductImportReport:
    plan = prepare_products(path, source=source, target_db=target_db)
    if dry_run:
        report = _report_from_plan(plan, dry_run=True)
        report.finished_at = iso_now()
        report.report_path = _write_report(report, report_dir)
        return report
    return commit_products(plan, target_db=target_db, report_dir=report_dir, backup_dir=backup_dir, history_repo=history_repo,
                           channel=channel)


def _write_report(report: ProductImportReport, report_dir: Path | None) -> str:
    directory = Path(report_dir) if report_dir else get_path("import_logs_dir")
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    suffix = "_dryrun" if report.dry_run else ""
    path = directory / f"products_import_{stamp}{suffix}.json"
    path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return str(path)
