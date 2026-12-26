"""Impor dataset lowongan anggota tim (CSV/XLSX/JSON/JSONL) ke SQLite melalui pipeline cleaning yang sama dengan scraper.

Dua fase agar UI dapat menampilkan preview dan meminta konfirmasi sebelum menulis:
1. ``prepare_jobs()``  : baca file -> validasi kolom/tipe -> record mentah -> clean_records() (normalisasi, dedup URL/fingerprint)
                         -> cek URL yang sudah ada di database. Tidak menulis apa pun.
2. ``commit_jobs()``   : backup SQLite -> daftarkan sumber -> upsert seluruh baris dalam SATU transaksi (rollback bila gagal)
                         -> catat riwayat impor -> laporan JSON.
``import_jobs()`` menggabungkan keduanya untuk CLI (``--dry-run`` = hanya fase 1).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import get_path
from src.database.connection import db_session
from src.database.maintenance import backup_sqlite
from src.database.repository import Repository
from src.scraper.base_scraper import RAW_FIELDS
from src.scraper.data_cleaner import clean_records, is_valid_url
from src.utils.datasets import read_tabular
from src.utils.time_utils import iso_now, parse_date

REQUIRED_COLUMNS = ("job_title", "job_url")
OPTIONAL_COLUMNS = (
    "job_id", "company_name", "company_industry", "category", "location", "city", "province", "country", "job_type",
    "work_mode", "education_level", "experience_level", "years_of_experience", "required_skills", "salary_min",
    "salary_max", "salary_period", "currency", "job_description", "qualifications", "benefits", "posted_date",
    "expired_date", "source", "search_keyword", "scraped_at",
)
DATE_COLUMNS = ("posted_date", "expired_date")
SOURCE_CODE_PATTERN = re.compile(r"^[a-z0-9_]{2,30}$")
MAX_ROWS_DEFAULT = 100_000
PREVIEW_COLUMNS = ("job_title", "company_name", "city", "province", "job_type", "work_mode", "salary_min", "salary_max",
                   "required_skills", "posted_date", "expired_date", "is_expired", "job_url")


@dataclass
class JobImportPlan:
    """Hasil fase persiapan (tanpa menulis database)."""
    file: str
    source: str
    started_at: str
    read: int = 0
    valid: int = 0
    invalid: list[dict[str, Any]] = field(default_factory=list)
    invalid_reasons: dict[str, int] = field(default_factory=dict)
    cleaned: list[dict[str, Any]] = field(default_factory=list)
    duplicates: int = 0
    rejected_by_cleaner: dict[str, int] = field(default_factory=dict)
    completeness_pct: dict[str, float] = field(default_factory=dict)
    existing_urls: set[str] = field(default_factory=set)
    existing_ids: set[str] = field(default_factory=set)
    issues: list[dict] = field(default_factory=list)
    sources_in_file: list[str] = field(default_factory=list)

    @property
    def will_insert(self) -> int:
        return sum(1 for r in self.cleaned if not self.exists(r))

    def exists(self, record: dict) -> bool:
        return record["job_url"] in self.existing_urls or record["job_id"] in self.existing_ids

    @property
    def will_update(self) -> int:
        return len(self.cleaned) - self.will_insert

    def preview_rows(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = []
        for record in self.cleaned[:limit]:
            row = {col: record.get(col) for col in PREVIEW_COLUMNS}
            if isinstance(row.get("required_skills"), list):
                row["required_skills"] = ", ".join(row["required_skills"])
            row["status"] = "sudah ada" if self.exists(record) else "baru"
            rows.append(row)
        return rows


@dataclass
class JobImportReport:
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
    cleaned: int = 0
    duplicates: int = 0
    rejected_by_cleaner: dict[str, int] = field(default_factory=dict)
    inserted: int = 0
    updated: int = 0
    skipped_existing: int = 0
    duplicate_existing: int = 0
    total_jobs_after: int | None = None
    backup: str | None = None
    report_path: str | None = None
    completeness_pct: dict[str, float] = field(default_factory=dict)
    status: str = "dry_run"
    error_message: str | None = None
    history_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_job_row(row: dict[str, Any], index: int) -> list[str]:
    issues: list[str] = []
    title = str(row.get("job_title") or "").strip()
    if len(title) < 2:
        issues.append("job_title kosong")
    url = str(row.get("job_url") or "").strip()
    if not is_valid_url(url):
        issues.append("job_url bukan URL http(s) yang valid")
    for column in DATE_COLUMNS:
        value = row.get(column)
        if value not in (None, "") and parse_date(str(value)) is None:
            issues.append(f"{column} tidak dikenali (gunakan YYYY-MM-DD)")
    for column in ("salary_min", "salary_max", "years_of_experience"):
        value = row.get(column)
        if value in (None, ""):
            continue
        text = str(value).strip()
        if re.fullmatch(r"-\s*\d+(?:[.,]\d+)?", text):
            issues.append(f"{column} tidak boleh negatif")
    return issues


def _skills(value: Any) -> Any:
    """Daftar skill untuk cleaner: list apa adanya, JSON array di-parse, teks dipisah koma/titik koma/pipa."""
    if value in (None, ""):
        return None
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in re.split(r"[;,|\n]", text) if part.strip()]


def to_raw_record(row: dict[str, Any], source: str) -> dict[str, Any]:
    """Petakan kolom dataset ke record mentah yang dipahami clean_record()."""
    record = {name: None for name in RAW_FIELDS}
    url = str(row.get("job_url") or "").strip()
    row_source = str(row.get("source") or source).strip().lower()
    location = row.get("location") or ", ".join(str(x) for x in (row.get("city"), row.get("province")) if x) or None
    record.update({
        "job_id": row.get("job_id") or f"{row_source}-{hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]}",
        "job_title": row.get("job_title"),
        "company_name": row.get("company_name"),
        "company_industry": row.get("company_industry"),
        "category_raw": row.get("category"),
        "location_raw": location,
        "city_raw": row.get("city"),
        "province_raw": row.get("province"),
        "country_raw": row.get("country"),
        "job_type_raw": row.get("job_type"),
        "work_mode_raw": row.get("work_mode"),
        "education_level_raw": row.get("education_level"),
        "experience_level_raw": row.get("experience_level"),
        "years_of_experience_raw": row.get("years_of_experience"),
        "required_skills_raw": _skills(row.get("required_skills")),
        "salary_min_raw": row.get("salary_min"),
        "salary_max_raw": row.get("salary_max"),
        "salary_period_raw": row.get("salary_period"),
        "currency_raw": row.get("currency"),
        "job_description_raw": row.get("job_description"),
        "qualifications_raw": row.get("qualifications"),
        "benefits_raw": row.get("benefits"),
        "posted_date_raw": row.get("posted_date"),
        "expired_date_raw": row.get("expired_date"),
        "source": row_source,
        "job_url": url,
        "search_keyword": row.get("search_keyword") or "import",
        "scraped_at": row.get("scraped_at") or iso_now(),
    })
    return record


def _check_source(source: str) -> str:
    source = source.strip().lower()
    if not SOURCE_CODE_PATTERN.fullmatch(source):
        raise ValueError("Kode sumber harus huruf kecil/angka/garis bawah, 2–30 karakter, mis. 'manual_tim' atau 'kampus'.")
    return source


def prepare_jobs(path: Path, *, source: str, repo: Repository | None = None, max_rows: int = MAX_ROWS_DEFAULT) -> JobImportPlan:
    """Fase 1: baca, validasi, bersihkan, dan bandingkan dengan database. Tidak menulis apa pun."""
    source = _check_source(source)
    plan = JobImportPlan(file=str(path), source=source, started_at=iso_now())
    rows = read_tabular(Path(path), max_rows=max_rows)
    plan.read = len(rows)
    if not rows:
        raise ValueError("File kosong: tidak ada baris data setelah header.")
    missing = [c for c in REQUIRED_COLUMNS if c not in rows[0]]
    if missing:
        if {"product_name", "product_url"} <= rows[0].keys():
            raise ValueError("File ini berisi produk. Buka tab Import Produk di Admin Data, lalu unggah file yang sama.")
        raise ValueError(f"Kolom wajib tidak ada: {missing}. Kolom tersedia: {sorted(rows[0])}. Lihat docs/JOB_DATA_SCHEMA.md.")

    raw_records: list[dict[str, Any]] = []
    raw_indexes: list[int] = []
    seen_ids: set[str] = set()
    for index, row in enumerate(rows, start=2):  # baris 1 = header
        issues = validate_job_row(row, index)
        if issues:
            plan.invalid.append({"row": index, "job_title": row.get("job_title"), "job_url": row.get("job_url"), "reasons": issues})
            for issue in issues:
                plan.invalid_reasons[issue] = plan.invalid_reasons.get(issue, 0) + 1
            continue
        raw = to_raw_record(row, source)
        if raw["job_id"] in seen_ids:
            plan.issues.append({"row": index, "reasons": ["ID lowongan duplikat dalam file."]})
            plan.duplicates += 1
            continue
        seen_ids.add(raw["job_id"])
        raw_records.append(raw)
        raw_indexes.append(index)
    plan.valid = len(raw_records)

    def on_skip(index: int, reason: str) -> None:
        plan.issues.append({"row": raw_indexes[index], "reasons": [reason]})

    cleaned, quality = clean_records(raw_records, on_skip=on_skip) if raw_records else ([], None)
    plan.cleaned = cleaned
    if quality is not None:
        plan.duplicates += quality.duplicate_count
        plan.rejected_by_cleaner = dict(quality.invalid_reasons)
        plan.completeness_pct = dict(quality.completeness_pct)
    plan.sources_in_file = sorted({record["source"] for record in cleaned})
    if repo is not None and cleaned:
        with db_session(repo.db_path) as conn:
            conn.execute("BEGIN")
            for start in range(0, len(cleaned), 400):
                chunk = cleaned[start:start + 400]
                marks = ",".join("?" for _ in chunk)
                params = [row["job_id"] for row in chunk] + [row["job_url"] for row in chunk]
                for job_id, job_url in conn.execute(
                    f"SELECT job_id, job_url FROM jobs WHERE job_id IN ({marks}) OR job_url IN ({marks})", params
                ):
                    plan.existing_ids.add(job_id)
                    plan.existing_urls.add(job_url)
    return plan


def _report_from_plan(plan: JobImportPlan, dry_run: bool) -> JobImportReport:
    return JobImportReport(file=plan.file, source=plan.source, dry_run=dry_run, started_at=plan.started_at, read=plan.read,
                           valid=plan.valid, invalid=plan.invalid, invalid_reasons=plan.invalid_reasons, cleaned=len(plan.cleaned),
                           duplicates=plan.duplicates, rejected_by_cleaner=plan.rejected_by_cleaner, issues=plan.issues,
                           completeness_pct=plan.completeness_pct)


def _record_history(repo: Repository | None, report: JobImportReport, channel: str) -> None:
    if repo is None:
        return
    try:
        report.history_id = repo.insert_import_history(
            data_type="jobs", file_name=Path(report.file).name, source_code=report.source, channel=channel,
            rows_read=report.read, rows_valid=report.valid, rows_invalid=len(report.invalid),
            rows_duplicate=report.duplicates + report.duplicate_existing,
            inserted=report.inserted, updated=report.updated, unchanged=0,
            skipped=report.skipped_existing + report.duplicates, failed=len(report.invalid) + sum(report.rejected_by_cleaner.values())
            if report.status != "failed" else report.read - report.duplicates - report.skipped_existing,
            status=report.status, backup_path=report.backup, report_path=report.report_path, message=report.error_message)
    except Exception:  # riwayat tidak boleh menggagalkan impor yang sudah tersimpan
        pass


def commit_jobs(plan: JobImportPlan, *, repo: Repository | None = None, backup: bool = True, report_dir: Path | None = None,
                backup_dir: Path | None = None, source_name: str | None = None, channel: str = "cli",
                update_existing: bool = True) -> JobImportReport:
    """Fase 2: backup, daftarkan sumber, upsert dalam satu transaksi, catat riwayat, tulis laporan."""
    report = _report_from_plan(plan, dry_run=False)
    repo = repo or Repository()
    if not plan.cleaned:
        report.status, report.error_message = "failed", "Tidak ada baris bersih yang dapat diimpor."
        report.finished_at = iso_now()
        report.report_path = _write_report(report, report_dir)
        _record_history(repo, report, channel)
        return report
    db_path = repo.db_path or get_path("database")
    try:
        with db_session(db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            if backup and Path(db_path).is_file():
                report.backup = str(backup_sqlite(Path(db_path), backup_dir, prefix="voicejob_before_import"))
            registered: set[str] = set()
            for record in plan.cleaned:
                existing = conn.execute("SELECT job_id FROM jobs WHERE job_id = ? OR job_url = ?",
                                        (record["job_id"], record["job_url"])).fetchall()
                if existing:
                    report.duplicate_existing += 1
                    if not update_existing:
                        report.skipped_existing += 1
                        continue
                    if len(existing) > 1:
                        raise ValueError(f"ID dan URL lowongan merujuk ke dua data berbeda: {record['job_url']}")
                code = record["source"]
                if code not in registered:
                    repo.register_source(code, source_name or f"Dataset tim ({code})", notes="Dataset anggota tim (impor)",
                                         connection=conn)
                    registered.add(code)
                repo.upsert_jobs([record], data_mode="offline", connection=conn)
                report.updated += bool(existing)
                report.inserted += not existing
            report.total_jobs_after = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        report.status = "success" if not (plan.invalid or plan.rejected_by_cleaner) else "partial"
    except Exception as exc:
        report.status, report.error_message = "failed", f"{exc.__class__.__name__}: {exc}"
        report.inserted = report.updated = 0
    report.finished_at = iso_now()
    try:
        report.report_path = _write_report(report, report_dir)
    except OSError as exc:
        report.error_message = f"{report.error_message or ''} Laporan JSON gagal ditulis: {exc}".strip()
    _record_history(repo, report, channel)
    return report


def import_jobs(path: Path, *, source: str, repo: Repository | None = None, dry_run: bool = False,
                backup: bool = True, report_dir: Path | None = None, backup_dir: Path | None = None,
                source_name: str | None = None, channel: str = "cli", record_history: bool = False) -> JobImportReport:
    """Jalur CLI: prepare lalu commit (atau hanya prepare bila dry_run)."""
    repo_for_plan = repo if repo is not None else (Repository() if not dry_run else None)
    plan = prepare_jobs(path, source=source, repo=repo_for_plan)
    if dry_run:
        report = _report_from_plan(plan, dry_run=True)
        report.finished_at = iso_now()
        report.report_path = _write_report(report, report_dir)
        if record_history:
            _record_history(repo_for_plan, report, channel)
        return report
    return commit_jobs(plan, repo=repo_for_plan, backup=backup, report_dir=report_dir, backup_dir=backup_dir,
                       source_name=source_name, channel=channel)


def _write_report(report: JobImportReport, report_dir: Path | None) -> str:
    directory = Path(report_dir) if report_dir else get_path("import_logs_dir")
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    suffix = "_dryrun" if report.dry_run else ""
    path = directory / f"jobs_import_{stamp}{suffix}.json"
    path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return str(path)
