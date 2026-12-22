"""Validasi, preview, dan impor transaksional master jabatan."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.database.connection import db_session
from src.database.maintenance import backup_sqlite
from src.database.roles import TIERS, RoleRepository
from src.products.categories import load_categories, words
from src.utils.datasets import MAX_UPLOAD_BYTES, read_tabular


@dataclass(frozen=True)
class MasterFormat:
    label: str
    keys: tuple[str, ...]
    required: tuple[str, ...]
    defaults: dict[str, Any]
    example: tuple

    @property
    def columns(self) -> tuple[str, ...]:
        return self.required + tuple(self.defaults)


FORMATS = {
    "job_categories": MasterFormat("Kategori pekerjaan", ("code",), ("code", "name"),
                                   {"description": "", "active": 1}, ("example_category", "Kategori contoh", "Deskripsi", 1)),
    "job_roles": MasterFormat("Jabatan", ("code",), ("code", "category_code", "name", "description"),
                              {"aliases": "", "active": 1},
                              ("example_role", "example_category", "Jabatan contoh", "Meninjau pesanan", "Alias; Job title", 1)),
    "role_skills": MasterFormat("Skill", ("role_code", "name"), ("role_code", "name"), {},
                                ("sales_executive", "Presentations")),
    "role_device_requirements": MasterFormat(
        "Spesifikasi perangkat", ("role_code", "tier"),
        ("role_code", "tier", "computer", "cpu_reference", "cpu_r23_multi", "ram_gb", "ssd_gb", "display", "connectivity", "reason"),
        {"gpu_vram_gb": 0},
        ("sales_executive", "MINIMUM", "laptop", "Core i3 / Ryzen 3", 3500, 8, 256,
         "Full HD", "Wi-Fi", "Menjalankan CRM dan presentasi", 0),
    ),
    "role_device_categories": MasterFormat(
        "Perangkat pendukung", ("role_code", "category", "keyword"), ("role_code", "category", "keyword", "reason"),
        {"match_terms": "", "priority": 90},
        ("sales_executive", "headset", "headset usb mikrofon", "Panggilan pelanggan", "headset; microphone", 90),
    ),
    "role_software_requirements": MasterFormat("Software", ("role_code", "name"), ("role_code", "name"), {},
                                               ("sales_executive", "Salesforce")),
    "job_role_mappings": MasterFormat("Pemetaan judul manual", ("job_title_key",), ("job_title_key", "role_code"), {},
                                      ("Staf relasi mitra", "sales_executive")),
}
NUMERIC_LIMITS = {"active": (0, 1), "priority": (1, 120), "cpu_r23_multi": (1, 200_000), "ram_gb": (1, 4096),
                  "ssd_gb": (1, 131_072), "gpu_vram_gb": (0, 1024)}
CODE_COLUMNS = {"code", "category_code", "role_code"}
CAPACITY_COLUMNS = ("cpu_r23_multi", "ram_gb", "ssd_gb", "gpu_vram_gb")


@dataclass
class MasterPlan:
    kind: str
    file_name: str
    rows: list[dict]
    update_existing: bool
    preview: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)


@dataclass
class MasterReport:
    read: int
    inserted: int = 0
    updated: int = 0
    duplicate: int = 0
    skipped: int = 0
    failed: int = 0
    issues: list[dict] = field(default_factory=list)
    status: str = "success"
    backup: str | None = None
    message: str | None = None
    history_id: int | None = None


def _normalize(raw: dict, format_spec: MasterFormat) -> dict:
    row: dict[str, Any] = {}
    for column in format_spec.columns:
        value = raw.get(column)
        if value is None or value == "":
            if column in format_spec.required:
                raise ValueError(f"{column} wajib diisi.")
            value = format_spec.defaults[column]
        text = str(value).strip()
        if column in NUMERIC_LIMITS:
            lower, upper = NUMERIC_LIMITS[column]
            if not re.fullmatch(r"[0-9]+", text) or len(text) > 8 or not lower <= int(text) <= upper:
                raise ValueError(f"{column} harus bilangan bulat {lower}–{upper}.")
            row[column] = int(text)
            continue
        if column in format_spec.required and not text:
            raise ValueError(f"{column} wajib diisi.")
        if len(text) > 4000:
            raise ValueError(f"{column} melebihi 4.000 karakter.")
        if column in CODE_COLUMNS and not re.fullmatch(r"[a-z][a-z0-9_]{1,79}", text):
            raise ValueError(f"{column} harus menggunakan kode huruf kecil, angka dan garis bawah.")
        row[column] = text
    for column, normalizer, options in (("tier", str.upper, TIERS),
                                         ("computer", str.lower, ("laptop", "desktop", "either"))):
        if column in row:
            row[column] = normalizer(row[column])
            if row[column] not in options:
                raise ValueError(f"{column} harus salah satu dari {', '.join(options)}.")
    if "category" in row and load_categories().get(row["category"]) is None:
        raise ValueError("Kategori perangkat tidak terdaftar di katalog.")
    if "keyword" in row and len(words(row["keyword"]).split()) < 2:
        raise ValueError("Kata kunci perangkat harus memuat minimal dua kata.")
    if "job_title_key" in row:
        row["job_title_key"] = words(row["job_title_key"])
        if not row["job_title_key"]:
            raise ValueError("Judul harus mengandung huruf atau angka.")
    return row


def _preview(conn, plan: MasterPlan) -> tuple[list[dict], list[dict]]:
    fmt = FORMATS[plan.kind]
    key_sql = " AND ".join(f"{key} = ?" for key in fmt.keys)
    seen = set()
    preview, issues = [], []
    for number, raw in enumerate(plan.rows, 2):
        try:
            row = _normalize(raw, fmt)
            for column, table in (("category_code", "job_categories"), ("role_code", "job_roles")):
                if column in row and conn.execute(f"SELECT 1 FROM {table} WHERE code = ?", (row[column],)).fetchone() is None:
                    raise ValueError(f"{column} '{row[column]}' belum ada.")
        except ValueError as exc:
            issues.append({"baris": number, "alasan": str(exc)})
            continue
        key = tuple(row[column] for column in fmt.keys)
        dedup_key = tuple(value.casefold() if column in {"name", "keyword"} else value
                          for column, value in zip(fmt.keys, key))
        if dedup_key in seen:
            preview.append({"baris": number, "aksi": "duplikat_file", **row})
            continue
        seen.add(dedup_key)
        old = conn.execute(f"SELECT * FROM {plan.kind} WHERE {key_sql}", key).fetchone()
        action = "tambah"
        if old is not None:
            action = "update" if plan.update_existing and any(old[col] != val for col, val in row.items()) else "lewati"
        preview.append({"baris": number, "aksi": action, **row})

    if plan.kind == "role_device_requirements":
        changed: dict[str, list[dict]] = {}
        for row in preview:
            if row["aksi"] in {"tambah", "update"}:
                changed.setdefault(row["role_code"], []).append(row)
        rejected = set()
        for code, rows in changed.items():
            tiers = {row["tier"]: row for row in conn.execute(
                "SELECT * FROM role_device_requirements WHERE role_code = ?", (code,))}
            tiers.update({row["tier"]: row for row in rows})
            if all(tier in tiers for tier in TIERS) and any(
                tiers["STANDARD"][column] < tiers["MINIMUM"][column] for column in CAPACITY_COLUMNS
            ):
                for row in rows:
                    rejected.add(row["baris"])
                    issues.append({"baris": row["baris"], "alasan": "Kapasitas STANDARD lebih rendah dari MINIMUM."})
        preview = [row for row in preview if row["baris"] not in rejected]
    return preview, issues


def prepare_master_rows(repo: RoleRepository, kind: str, file_name: str, rows: list[dict],
                        *, update_existing: bool = False) -> MasterPlan:
    if not rows:
        raise ValueError("File kosong: tidak ada baris data setelah header.")
    required = set(FORMATS[kind].required)
    missing = required - rows[0].keys()
    if missing:
        raise ValueError(f"Kolom wajib tidak ada: {', '.join(sorted(missing))}.")
    plan = MasterPlan(kind, file_name, rows, update_existing)
    with db_session(repo.db_path) as conn:
        conn.execute("BEGIN")
        plan.preview, plan.issues = _preview(conn, plan)
    return plan


def prepare_master(repo: RoleRepository, kind: str, path: Path, *, update_existing: bool = False) -> MasterPlan:
    rows = read_tabular(path, max_bytes=MAX_UPLOAD_BYTES, max_rows=20_000, suffixes={".csv", ".xlsx"})
    return prepare_master_rows(repo, kind, path.name, rows, update_existing=update_existing)


def _history(conn, plan: MasterPlan, report: MasterReport) -> int:
    invalid = sum(issue["baris"] is not None and not issue["alasan"].startswith("Transaksi dibatalkan:")
                  for issue in report.issues)
    return conn.execute(
        """INSERT INTO import_history
           (data_type, file_name, rows_read, rows_valid, rows_invalid, rows_duplicate,
            inserted, updated, skipped, failed, status, backup_path, message)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (plan.kind, plan.file_name, report.read, report.read - invalid, invalid,
         report.duplicate, report.inserted, report.updated, report.skipped, report.failed, report.status,
         report.backup, report.message),
    ).lastrowid


def commit_master(repo: RoleRepository, plan: MasterPlan) -> MasterReport:
    report = MasterReport(len(plan.rows))
    fmt = FORMATS[plan.kind]
    fields = ", ".join(fmt.columns)
    placeholders = ", ".join("?" for _ in fmt.columns)
    changes = ", ".join(f"{column} = excluded.{column}" for column in fmt.columns if column not in fmt.keys)
    conflict = f"DO UPDATE SET {changes}" if changes and plan.update_existing else "DO NOTHING"
    current_row = None
    try:
        with db_session(repo.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            preview, report.issues = _preview(conn, plan)
            report.failed = len(report.issues)
            report.duplicate = sum(row["aksi"] in {"update", "lewati", "duplikat_file"} for row in preview)
            report.skipped = sum(row["aksi"] in {"lewati", "duplikat_file"} for row in preview)
            writes = [row for row in preview if row["aksi"] in {"tambah", "update"}]
            if writes:
                report.backup = str(backup_sqlite(repo.db_path, prefix=f"voicejob_before_{plan.kind}"))
            for row in writes:
                current_row = row["baris"]
                conn.execute(
                    f"INSERT INTO {plan.kind} ({fields}) VALUES ({placeholders}) ON CONFLICT ({', '.join(fmt.keys)}) {conflict}",
                    tuple(row[column] for column in fmt.columns),
                )
                report.inserted += row["aksi"] == "tambah"
                report.updated += row["aksi"] == "update"
            current_row = None
            report.status = "partial" if report.failed and preview else "failed" if report.failed else "success"
            report.history_id = _history(conn, plan, report)
    except (sqlite3.Error, OSError) as exc:
        report.inserted = report.updated = 0
        report.failed = report.read - report.skipped
        report.status, report.message = "failed", str(exc)
        report.issues.append({"baris": current_row, "alasan": f"Transaksi dibatalkan: {exc}"})
        try:
            with db_session(repo.db_path) as conn:
                report.history_id = _history(conn, plan, report)
        except sqlite3.Error:
            report.history_id = None
    return report
