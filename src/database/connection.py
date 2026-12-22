"""Koneksi SQLite dan inisialisasi skema otomatis."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from src.config import PROJECT_ROOT, get_path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Sumber data yang dipakai aplikasi. Hasil verifikasi robots.txt dicatat di docs/analysis/source_feasibility.md
DEFAULT_SOURCES = [
    (
        "kalibrr",
        "Kalibrr Indonesia",
        "https://www.kalibrr.com",
        1,
        "robots.txt hanya melarang /root dan /candidate/profile; halaman pencarian server-side (__NEXT_DATA__).",
    ),
    (
        "lokerindonesia",
        "LokerIndonesia.com",
        "https://www.lokerindonesia.com",
        1,
        "robots.txt mengizinkan seluruh path; halaman detail memuat JSON-LD JobPosting.",
    ),
    (
        "dealls",
        "Dealls",
        "https://dealls.com",
        1,
        "robots.txt Allow: /; ToS tidak melarang pengambilan data lowongan publik. Daftar lowongan client-side, "
        "sehingga adapter memakai sitemap-dynamic.xml resmi + halaman detail (__NEXT_DATA__ dan JSON-LD JobPosting).",
    ),
    (
        "jooble",
        "Jooble Indonesia (API resmi)",
        "https://id.jooble.org",
        1,
        "Diakses hanya lewat API resmi POST /api/<key> (daftar gratis di /api/about); HTML situs tidak di-scrape "
        "karena robots.txt melarang halaman hasil dan situs memakai Cloudflare. Key disimpan di .env.",
    ),
    (
        "karirhub",
        "Karirhub Kemnaker",
        "https://karirhub.kemnaker.go.id",
        1,
        "Portal resmi Kementerian Ketenagakerjaan. robots.txt Allow: / (melarang /api/, /auth/, /login). Pencarian kata "
        "kunci situs memakai /api/ (dilarang robots) sehingga adapter membaca halaman daftar terbaru "
        "/lowongan-dalam-negeri/lowongan?page=n (server-rendered, 18/halaman), menyaring judul sesuai kata kunci, "
        "lalu membaca halaman detail publik. Diverifikasi 18 Des 2026.",
    ),
    (
        "remotive",
        "Remotive (API resmi, remote internasional)",
        "https://remotive.com",
        1,
        "Hanya lewat API publik resmi GET /api/remote-jobs (tanpa key). Ketentuan Remotive: cantumkan Remotive sebagai "
        "sumber dan tautkan ke URL Remotive, maksimal 4 permintaan/hari (cache lokal 6 jam), data tertunda 24 jam. "
        "Hanya lowongan dengan wilayah pelamar Worldwide/Anywhere/Asia/APAC/Indonesia yang disimpan "
        "(country = 'Remote Worldwide'). Diverifikasi 18 Des 2026.",
    ),
]


def get_db_path() -> Path:
    return get_path("database")


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Membuka koneksi SQLite dengan foreign key aktif dan row factory dict-like."""
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager: commit saat sukses, rollback saat error, selalu menutup koneksi."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> Path:
    """Membuat seluruh tabel (idempoten) dan mengisi tabel job_sources."""
    path = db_path or get_db_path()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with db_session(path) as conn:
        conn.executescript(schema_sql)
        conn.executemany(
            """
            INSERT INTO job_sources (source_code, source_name, base_url, robots_allowed, notes)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_code) DO UPDATE SET
                source_name = excluded.source_name,
                base_url = excluded.base_url,
                robots_allowed = excluded.robots_allowed,
                notes = excluded.notes
            """,
            DEFAULT_SOURCES,
        )
    return path


def database_exists() -> bool:
    return get_db_path().exists()


def relative_db_path() -> str:
    try:
        return str(get_db_path().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(get_db_path())
