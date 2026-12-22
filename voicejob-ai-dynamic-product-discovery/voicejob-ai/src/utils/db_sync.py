"""Persistensi database SQLite pada hosting tanpa disk permanen (mis. Hugging Face Spaces tier gratis).

Mekanisme (opsional, aktif hanya bila environment variable diset):
- VOICEJOB_HF_DATASET_REPO = "<user>/<repo>" (repo Dataset privat di Hugging Face Hub sebagai tempat cadangan)
- HF_TOKEN = token tulis Hugging Face
Saat start, `restore()` mengunduh voicejob.db terbaru dari repo bila database lokal belum ada (atau
VOICEJOB_HF_RESTORE=1). Setelah perubahan penting (jawaban UAT, scraping), `schedule_upload()` mengunggah salinan
konsisten (API backup SQLite) di thread latar dengan jeda debounce agar tidak membanjiri Hub.
Tanpa variabel tersebut seluruh fungsi menjadi no-op sehingga perilaku lokal tidak berubah.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

from src.config import get_path
from src.utils.logging_config import get_logger

logger = get_logger("db_sync")

ENV_REPO = "VOICEJOB_HF_DATASET_REPO"
ENV_TOKEN = "HF_TOKEN"
REMOTE_NAME = "voicejob.db"
_DEBOUNCE_SEC = float(os.environ.get("VOICEJOB_HF_UPLOAD_DEBOUNCE_SEC", "20"))
_lock = threading.Lock()
_timer: threading.Timer | None = None
_last_upload_at: float | None = None
_last_error: str | None = None


def enabled() -> bool:
    return bool(os.environ.get(ENV_REPO) and os.environ.get(ENV_TOKEN))


def status() -> dict:
    return {"enabled": enabled(), "repo": os.environ.get(ENV_REPO), "last_upload_at": _last_upload_at,
            "last_error": _last_error}


def _snapshot(db_path: Path) -> Path:
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(tmp)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    return Path(tmp)


def upload_now(db_path: Path | None = None) -> bool:
    """Mengunggah salinan database ke repo Dataset. Mengembalikan True bila berhasil."""
    global _last_upload_at, _last_error
    if not enabled():
        return False
    db_path = db_path or get_path("database")
    if not db_path.exists():
        return False
    snap = None
    try:
        from huggingface_hub import HfApi

        api = HfApi(token=os.environ[ENV_TOKEN])
        repo = os.environ[ENV_REPO]
        api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True)
        snap = _snapshot(db_path)
        api.upload_file(path_or_fileobj=str(snap), path_in_repo=REMOTE_NAME, repo_id=repo, repo_type="dataset",
                        commit_message=f"backup voicejob.db {time.strftime('%Y-%m-%d %H:%M:%S')}")
        _last_upload_at = time.time()
        _last_error = None
        logger.info("Database diunggah ke dataset %s", repo)
        return True
    except Exception as exc:  # jaringan/izin: jangan menjatuhkan aplikasi
        _last_error = f"{exc.__class__.__name__}: {exc}"
        logger.warning("Unggah database gagal: %s", _last_error)
        return False
    finally:
        if snap is not None:
            try:
                snap.unlink()
            except OSError:
                pass


def schedule_upload(delay_sec: float | None = None) -> None:
    """Menjadwalkan unggahan dengan debounce; aman dipanggil berkali-kali."""
    global _timer
    if not enabled():
        return
    delay = _DEBOUNCE_SEC if delay_sec is None else delay_sec
    with _lock:
        if _timer is not None:
            _timer.cancel()
        _timer = threading.Timer(delay, upload_now)
        _timer.daemon = True
        _timer.start()


def restore(force: bool = False, quiet: bool = False) -> bool:
    """Mengunduh database dari repo Dataset bila database lokal belum ada (atau force)."""
    if not enabled():
        if not quiet:
            print("db_sync nonaktif (VOICEJOB_HF_DATASET_REPO / HF_TOKEN belum diset).")
        return False
    db_path = get_path("database")
    if db_path.exists() and not force and os.environ.get("VOICEJOB_HF_RESTORE", "0") != "1":
        if not quiet:
            print(f"Database lokal sudah ada ({db_path}); tidak diunduh ulang.")
        return False
    try:
        from huggingface_hub import hf_hub_download

        path = hf_hub_download(os.environ[ENV_REPO], REMOTE_NAME, repo_type="dataset", token=os.environ[ENV_TOKEN])
        src = sqlite3.connect(path)
        if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            src.close()
            raise RuntimeError("file cadangan rusak")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        dst = sqlite3.connect(str(db_path))
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
        if not quiet:
            print(f"Database dipulihkan dari {os.environ[ENV_REPO]} -> {db_path}")
        return True
    except Exception as exc:
        logger.warning("Pemulihan database dari Hub gagal: %s", exc)
        if not quiet:
            print(f"Pemulihan gagal: {exc}")
        return False
