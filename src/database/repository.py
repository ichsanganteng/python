"""Lapisan akses data (repository) dengan parameterized queries untuk seluruh tabel."""
from __future__ import annotations

import json
import sqlite3
from contextlib import nullcontext
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from src.config import load_settings
from src.database.connection import db_session, init_db
from src.nlp.dictionaries import ALLOWED_JOB_COUNTRIES
from src.utils.time_utils import iso_now

JOB_COLUMNS = [
    "job_id", "job_title", "company_name", "company_industry", "category", "province", "city",
    "country", "job_type", "work_mode", "education_level", "experience_level",
    "years_of_experience", "required_skills", "salary_min", "salary_max", "salary_period",
    "currency", "job_description", "qualifications", "benefits", "posted_date", "expired_date",
    "is_expired", "source", "job_url", "search_keyword", "scraped_at", "fingerprint", "data_mode",
]


def _dumps(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    if "required_skills" in data and isinstance(data["required_skills"], str):
        try:
            data["required_skills"] = json.loads(data["required_skills"])
        except json.JSONDecodeError:
            data["required_skills"] = [s.strip() for s in data["required_skills"].split(",") if s.strip()]
    return data


def expired_condition_sql(today: date | None = None) -> tuple[str, dict[str, str]]:
    """Kondisi SQL "kedaluwarsa per HARI INI" (aturan sama dengan data_cleaner.clean_record).

    Kolom is_expired hanya benar pada hari scraping; lowongan yang tenggatnya lewat sesudah itu ikut dianggap
    kedaluwarsa saat dibaca, tanpa mengubah atau menghapus baris tersimpan (audit 18 Des 2026: 8 lowongan
    Kalibrr lewat tenggat tetapi masih berstatus aktif).
    """
    today = today or date.today()
    max_age = int(load_settings()["scraper"].get("max_posting_age_days", 180))
    cond = ("(is_expired = 1 OR (expired_date IS NOT NULL AND expired_date < :exp_today) "
            "OR (expired_date IS NULL AND posted_date IS NOT NULL AND posted_date < :exp_oldest_posting))")
    return cond, {"exp_today": today.isoformat(), "exp_oldest_posting": (today - timedelta(days=max_age)).isoformat()}


class Repository:
    """Satu kelas repository sederhana agar mudah dipelajari; setiap metode = satu tanggung jawab."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path
        init_db(db_path)

    # ------------------------------------------------------------------ jobs
    def upsert_jobs(self, jobs: Iterable[dict[str, Any]], data_mode: str = "live",
                    *, connection: sqlite3.Connection | None = None) -> int:
        """Menyimpan lowongan bersih. Konflik pada job_id/job_url diperbarui. Mengembalikan jumlah baris."""
        rows = []
        for job in jobs:
            record = {col: job.get(col) for col in JOB_COLUMNS}
            record["required_skills"] = _dumps(job.get("required_skills") or [])
            record["country"] = job.get("country") or "Indonesia"
            record["is_expired"] = 1 if job.get("is_expired") else 0
            record["data_mode"] = job.get("data_mode") or data_mode
            record["scraped_at"] = job.get("scraped_at") or iso_now()
            if not record["job_id"] or not record["job_title"] or not record["job_url"] or not record["source"]:
                continue
            rows.append(record)
        if not rows:
            return 0
        placeholders = ", ".join(f":{c}" for c in JOB_COLUMNS)
        updates = ", ".join(f"{c} = excluded.{c}" for c in JOB_COLUMNS if c not in ("job_id",))
        sql = (
            f"INSERT INTO jobs ({', '.join(JOB_COLUMNS)}) VALUES ({placeholders}) "
            f"ON CONFLICT(job_id) DO UPDATE SET {updates}"
        )
        with (nullcontext(connection) if connection is not None else db_session(self.db_path)) as conn:
            for record in rows:
                try:
                    conn.execute(sql, record)
                except sqlite3.IntegrityError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
                        raise
                    # job_url sama dengan job_id berbeda (duplikat lintas id): perbarui berdasarkan URL.
                    result = conn.execute(
                        f"UPDATE jobs SET {', '.join(f'{c} = :{c}' for c in JOB_COLUMNS if c not in ('job_id', 'job_url'))} "
                        "WHERE job_url = :job_url",
                        record,
                    )
                    if result.rowcount != 1:
                        raise
        return len(rows)

    def fetch_jobs(
        self,
        keyword: str | None = None,
        province: str | None = None,
        city: str | None = None,
        category: str | None = None,
        source: str | None = None,
        job_type: str | None = None,
        work_mode: str | None = None,
        education_level: str | None = None,
        experience_level: str | None = None,
        min_salary: float | None = None,
        posted_after: str | None = None,
        include_expired: bool = True,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        clauses = [f"country IN ({', '.join(':country' + str(i) for i in range(len(ALLOWED_JOB_COUNTRIES)))})"]
        params: dict[str, Any] = {f"country{i}": c for i, c in enumerate(ALLOWED_JOB_COUNTRIES)}
        if keyword:
            clauses.append("(job_title LIKE :kw OR job_description LIKE :kw OR required_skills LIKE :kw)")
            params["kw"] = f"%{keyword}%"
        for col, val in (
            ("province", province), ("city", city), ("category", category), ("source", source),
            ("job_type", job_type), ("work_mode", work_mode), ("education_level", education_level),
            ("experience_level", experience_level),
        ):
            if val:
                clauses.append(f"{col} = :{col}")
                params[col] = val
        if min_salary:
            clauses.append("(salary_max >= :min_salary OR salary_min >= :min_salary)")
            params["min_salary"] = min_salary
        if posted_after:
            clauses.append("posted_date >= :posted_after")
            params["posted_after"] = posted_after
        expired_cond, expired_params = expired_condition_sql()
        params.update(expired_params)
        if not include_expired:
            clauses.append(f"NOT {expired_cond}")
        sql = (f"SELECT *, {expired_cond} AS expired_now FROM jobs WHERE {' AND '.join(clauses)} "
               "ORDER BY posted_date DESC, scraped_at DESC")
        if limit:
            sql += f" LIMIT {int(limit)}"
        with db_session(self.db_path) as conn:
            rows = [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
        for row in rows:  # is_expired yang dikembalikan = status per hari ini; kolom tersimpan tidak diubah
            row["is_expired"] = int(row.pop("expired_now") or 0)
        return rows

    def count_jobs_by_status(self) -> dict[str, int]:
        """Jumlah lowongan aktif / kedaluwarsa per HARI INI (konsisten dengan fetch_jobs)."""
        cond, params = expired_condition_sql()
        with db_session(self.db_path) as conn:
            row = conn.execute(f"SELECT SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) AS expired, COUNT(*) AS total FROM jobs",
                               params).fetchone()
        expired = int(row["expired"] or 0)
        return {"total": int(row["total"]), "expired": expired, "active": int(row["total"]) - expired}

    def recent_job_urls(self, days: int = 7) -> set[str]:
        """URL lowongan yang diambil dalam `days` hari terakhir; dipakai scraper agar tidak mengunduh ulang detail."""
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        with db_session(self.db_path) as conn:
            rows = conn.execute("SELECT job_url FROM jobs WHERE scraped_at >= ?", (cutoff,)).fetchall()
        return {r[0] for r in rows}

    def fetch_jobs_by_ids(self, job_ids: list[str]) -> list[dict[str, Any]]:
        if not job_ids:
            return []
        marks = ",".join("?" for _ in job_ids)
        with db_session(self.db_path) as conn:
            rows = conn.execute(f"SELECT * FROM jobs WHERE job_id IN ({marks})", job_ids).fetchall()
        return [_row_to_dict(r) for r in rows]

    def count_jobs(self) -> int:
        with db_session(self.db_path) as conn:
            return conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    def existing_job_urls(self, urls: Iterable[str]) -> set[str]:
        """Subset URL yang sudah tersimpan (untuk membedakan baris baru vs diperbarui saat impor)."""
        urls = [u for u in dict.fromkeys(urls) if u]
        found: set[str] = set()
        with db_session(self.db_path) as conn:
            for start in range(0, len(urls), 500):
                chunk = urls[start:start + 500]
                marks = ",".join("?" for _ in chunk)
                found.update(r[0] for r in conn.execute(f"SELECT job_url FROM jobs WHERE job_url IN ({marks})", chunk))
        return found

    def register_source(self, source_code: str, source_name: str, base_url: str = "", robots_allowed: int = 1,
                        notes: str | None = None, *, connection: sqlite3.Connection | None = None) -> None:
        """Daftarkan sumber lowongan (dibutuhkan FK jobs.source) tanpa menimpa deskripsi sumber yang sudah ada."""
        with (nullcontext(connection) if connection is not None else db_session(self.db_path)) as conn:
            conn.execute(
                """INSERT INTO job_sources (source_code, source_name, base_url, robots_allowed, notes)
                   VALUES (?, ?, ?, ?, ?) ON CONFLICT(source_code) DO NOTHING""",
                (source_code, source_name, base_url or "", int(robots_allowed), notes),
            )

    def list_sources(self) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM job_sources ORDER BY source_code").fetchall()]

    def distinct_values(self, column: str) -> list[str]:
        if column not in JOB_COLUMNS:
            raise ValueError(f"Kolom tidak valid: {column}")
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                f"SELECT DISTINCT {column} FROM jobs WHERE {column} IS NOT NULL AND {column} != '' ORDER BY {column}"
            ).fetchall()
        return [r[0] for r in rows]

    def dashboard_stats(self) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            q = lambda sql, *p: conn.execute(sql, p).fetchall()  # noqa: E731
            stats = {
                "total_jobs": q("SELECT COUNT(*) FROM jobs")[0][0],
                "total_sources": q("SELECT COUNT(DISTINCT source) FROM jobs")[0][0],
                "total_companies": q("SELECT COUNT(DISTINCT company_name) FROM jobs WHERE company_name IS NOT NULL")[0][0],
                "total_searches": q("SELECT COUNT(*) FROM search_history")[0][0],
                "searches_today": q("SELECT COUNT(*) FROM search_history "
                                    "WHERE date(created_at, '+7 hours') = date('now', '+7 hours')")[0][0],
                "last_scraped_at": (q("SELECT MAX(scraped_at) FROM jobs")[0][0]),
                "jobs_with_salary": q("SELECT COUNT(*) FROM jobs WHERE salary_min IS NOT NULL OR salary_max IS NOT NULL")[0][0],
                "by_category": [dict(r) for r in q("SELECT COALESCE(category,'Tidak diketahui') AS label, COUNT(*) AS total FROM jobs GROUP BY label ORDER BY total DESC")],
                "by_province": [dict(r) for r in q("SELECT COALESCE(province,'Tidak diketahui') AS label, COUNT(*) AS total FROM jobs GROUP BY label ORDER BY total DESC")],
                "by_city": [dict(r) for r in q("SELECT COALESCE(city,'Tidak diketahui') AS label, COUNT(*) AS total FROM jobs GROUP BY label ORDER BY total DESC LIMIT 15")],
                "by_job_type": [dict(r) for r in q("SELECT COALESCE(job_type,'Tidak diketahui') AS label, COUNT(*) AS total FROM jobs GROUP BY label ORDER BY total DESC")],
                "by_work_mode": [dict(r) for r in q("SELECT COALESCE(work_mode,'Tidak diketahui') AS label, COUNT(*) AS total FROM jobs GROUP BY label ORDER BY total DESC")],
                "by_source": [dict(r) for r in q("SELECT source AS label, COUNT(*) AS total, MAX(scraped_at) AS last_scraped FROM jobs GROUP BY source")],
                "salary_rows": [dict(r) for r in q("SELECT salary_min, salary_max FROM jobs WHERE currency = 'IDR' AND salary_period = 'month' AND (salary_min IS NOT NULL OR salary_max IS NOT NULL)")],
                "data_modes": [dict(r) for r in q("SELECT data_mode AS label, COUNT(*) AS total FROM jobs GROUP BY data_mode")],
            }
        stats.update({f"{k}_jobs": v for k, v in self.count_jobs_by_status().items() if k != "total"})
        return stats

    # ------------------------------------------------- speech / nlp / search
    def insert_transcription(self, **fields: Any) -> int:
        cols = ["input_type", "file_name", "duration_sec", "model_name", "language", "transcript",
                "corrected_transcript", "processing_time_ms", "status", "error_message"]
        return self._insert("speech_transcriptions", cols, fields)

    def update_transcription_correction(self, transcription_id: int, corrected_text: str) -> None:
        with db_session(self.db_path) as conn:
            conn.execute(
                "UPDATE speech_transcriptions SET corrected_transcript = ? WHERE transcription_id = ?",
                (corrected_text, transcription_id),
            )

    def insert_nlp_result(self, **fields: Any) -> int:
        fields["entities_json"] = _dumps(fields.get("entities_json") or {})
        cols = ["transcription_id", "input_text", "intent", "intent_confidence", "entities_json", "processing_time_ms"]
        return self._insert("nlp_results", cols, fields)

    def insert_search(self, **fields: Any) -> int:
        fields["sources_used"] = _dumps(fields.get("sources_used") or [])
        cols = ["input_mode", "raw_text", "transcription_id", "nlp_id", "data_mode", "sources_used",
                "total_candidates", "total_results", "processing_time_ms", "status", "error_message"]
        return self._insert("search_history", cols, fields)

    def insert_recommendations(self, search_id: int, items: Iterable[dict[str, Any]]) -> int:
        cols = ["search_id", "job_id", "rank", "final_score", "category_label", "job_score", "skill_score",
                "location_score", "experience_score", "education_score", "salary_score", "matched_skills",
                "missing_skills", "unknown_fields", "reason", "baseline_rank"]
        rows = []
        for item in items:
            row = {c: item.get(c) for c in cols}
            row["search_id"] = search_id
            for c in ("matched_skills", "missing_skills", "unknown_fields"):
                row[c] = _dumps(item.get(c) or [])
            rows.append(row)
        if not rows:
            return 0
        sql = (f"INSERT OR REPLACE INTO job_recommendations ({', '.join(cols)}) "
               f"VALUES ({', '.join(':' + c for c in cols)})")
        with db_session(self.db_path) as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def fetch_search_history(self, limit: int = 100) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT s.*, n.intent, n.entities_json, t.transcript, t.model_name
                FROM search_history s
                LEFT JOIN nlp_results n ON n.nlp_id = s.nlp_id
                LEFT JOIN speech_transcriptions t ON t.transcription_id = s.transcription_id
                ORDER BY s.search_id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def fetch_recommendations(self, search_id: int) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT r.*, j.job_title, j.company_name, j.city, j.province, j.salary_min, j.salary_max,
                       j.currency, j.salary_period, j.work_mode, j.job_type, j.job_url, j.source, j.required_skills
                FROM job_recommendations r JOIN jobs j ON j.job_id = r.job_id
                WHERE r.search_id = ? ORDER BY r.rank
                """,
                (search_id,),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    # ------------------------------------------------------------- scraping
    def insert_scraping_log(self, **fields: Any) -> int:
        cols = ["source", "search_keyword", "started_at", "finished_at", "pages_requested", "pages_success",
                "records_parsed", "records_valid", "records_duplicate", "records_invalid", "avg_response_ms",
                "status", "structure_warning", "error_message"]
        fields["structure_warning"] = 1 if fields.get("structure_warning") else 0
        return self._insert("scraping_logs", cols, fields)

    def fetch_scraping_logs(self, limit: int = 200) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM scraping_logs ORDER BY log_id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ----------------------------------------------------------- evaluation
    def insert_evaluation(self, module: str, metric_name: str, metric_value: float | None,
                          dataset_name: str | None = None, sample_size: int | None = None,
                          details: Any = None) -> int:
        return self._insert(
            "evaluation_results",
            ["module", "metric_name", "metric_value", "dataset_name", "sample_size", "details_json"],
            {"module": module, "metric_name": metric_name, "metric_value": metric_value,
             "dataset_name": dataset_name, "sample_size": sample_size, "details_json": _dumps(details)},
        )

    def fetch_evaluations(self, module: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM evaluation_results"
        params: tuple = ()
        if module:
            sql += " WHERE module = ?"
            params = (module,)
        sql += " ORDER BY evaluation_id DESC"
        with db_session(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    # -------------------------------------------------------- riwayat impor
    IMPORT_HISTORY_COLS = ["data_type", "file_name", "source_code", "channel", "rows_read", "rows_valid", "rows_invalid",
                           "rows_duplicate", "inserted", "updated", "unchanged", "skipped", "failed", "status",
                           "backup_path", "report_path", "message"]

    def insert_import_history(self, **fields: Any) -> int:
        """Catat satu eksekusi impor (tabel audit; tidak menyentuh jobs/products)."""
        fields.setdefault("channel", "ui")
        return self._insert("import_history", self.IMPORT_HISTORY_COLS, fields)

    def fetch_import_history(self, limit: int = 200) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM import_history ORDER BY import_id DESC LIMIT ?", (limit,)).fetchall()]

    def delete_import_history(self, import_ids: Iterable[int] | None = None) -> int:
        """Hapus riwayat impor (semua bila import_ids None). Data utama hasil impor tidak ikut terhapus."""
        with db_session(self.db_path) as conn:
            if import_ids is None:
                return conn.execute("DELETE FROM import_history").rowcount
            ids = [int(i) for i in import_ids]
            if not ids:
                return 0
            marks = ",".join("?" for _ in ids)
            return conn.execute(f"DELETE FROM import_history WHERE import_id IN ({marks})", ids).rowcount

    # ------------------------------------------------------------------ UAT
    def insert_uat_response(self, **fields: Any) -> int:
        cols = ["respondent_code", "respondent_group", "consent", "tasks_completed",
                "q1_kemudahan", "q2_kejelasan", "q3_suara", "q4_ekstraksi", "q5_relevansi", "q6_kecepatan",
                "q7_kelengkapan", "q8_manfaat", "q9_kepuasan", "q10_gunakan_lagi", "suggestions"]
        fields["consent"] = 1 if fields.get("consent") else 0
        return self._insert("uat_responses", cols, fields)

    def fetch_uat_responses(self) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM uat_responses ORDER BY response_id").fetchall()]

    def delete_uat_response(self, respondent_code: str) -> None:
        with db_session(self.db_path) as conn:
            conn.execute("DELETE FROM uat_responses WHERE respondent_code = ?", (respondent_code,))

    # --------------------------------------------------------------- helper
    def _insert(self, table: str, cols: list[str], fields: dict[str, Any]) -> int:
        row = {c: fields.get(c) for c in cols}
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})"
        with db_session(self.db_path) as conn:
            cur = conn.execute(sql, row)
            return int(cur.lastrowid)
