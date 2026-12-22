"""Deploy VoiceJob AI ke Hugging Face Spaces (Docker SDK) dengan satu perintah.

Prasyarat: `hf auth login` (atau env HF_TOKEN dengan izin write). Contoh:
    python scripts/deploy_hf_space.py --space <username>/voicejob-ai --private
    python scripts/deploy_hf_space.py --space <username>/voicejob-ai --dataset <username>/voicejob-db

Yang dilakukan: membuat Space (bila belum ada), menyalin proyek ke folder sementara tanpa .venv/models/.env/backups,
menambahkan front matter README untuk Space, mengunggah, lalu (opsional) mengeset secret VOICEJOB_HF_DATASET_REPO
dan HF_TOKEN agar database SQLite dicadangkan ke repo Dataset privat (persistensi tanpa disk berbayar).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_DIRS = {".venv", "models", "__pycache__", ".pytest_cache", ".git", "backups", ".idea", ".vscode", "tmp"}
EXCLUDE_FILES = {".env"}
EXCLUDE_SUFFIXES = {".pyc", ".log", ".db-wal", ".db-shm", ".zip", ".docx"}
FRONT_MATTER = """---
title: VoiceJob AI
emoji: 🎙️
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Rekomendasi lowongan kerja Indonesia berbasis Speech Recognition + NLP + Web Scraping
---

"""


def _ignore(directory: str, names: list[str]) -> set[str]:
    skipped = set()
    for name in names:
        p = Path(directory) / name
        if name in EXCLUDE_DIRS or name in EXCLUDE_FILES or p.suffix in EXCLUDE_SUFFIXES:
            skipped.add(name)
    return skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy ke Hugging Face Spaces")
    parser.add_argument("--space", required=True, help="<username>/<nama-space>")
    parser.add_argument("--dataset", default=None, help="<username>/<repo-dataset> untuk cadangan database (opsional)")
    parser.add_argument("--private", action="store_true", help="Space privat (default publik)")
    parser.add_argument("--token", default=os.environ.get("HF_TOKEN"), help="Token HF (default: env HF_TOKEN / login hf)")
    args = parser.parse_args()
    try:
        from huggingface_hub import HfApi
    except ImportError:
        sys.exit("huggingface_hub belum terpasang: pip install -r requirements.txt")
    api = HfApi(token=args.token)
    try:
        who = api.whoami()
    except Exception as exc:  # belum login
        sys.exit(f"Belum login Hugging Face ({exc.__class__.__name__}). Jalankan `hf auth login` atau set HF_TOKEN.")
    print(f"Login sebagai: {who.get('name')}")
    api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "space"
        shutil.copytree(ROOT, staging, ignore=_ignore)
        (staging / "models").mkdir(exist_ok=True)
        (staging / "models" / ".gitkeep").touch()
        readme = staging / "README.md"
        readme.write_text(FRONT_MATTER + readme.read_text(encoding="utf-8"), encoding="utf-8")
        api.upload_folder(folder_path=str(staging), repo_id=args.space, repo_type="space",
                          commit_message="Deploy VoiceJob AI")
    if args.dataset:
        api.create_repo(args.dataset, repo_type="dataset", private=True, exist_ok=True)
        api.add_space_secret(args.space, "VOICEJOB_HF_DATASET_REPO", args.dataset)
        token = args.token or api.token
        if token:
            api.add_space_secret(args.space, "HF_TOKEN", token)
        print(f"Cadangan database diarahkan ke dataset privat {args.dataset}")
    print(f"Selesai. Pantau build di https://huggingface.co/spaces/{args.space} (build pertama ±5–10 menit: "
          f"instal dependensi + unduh model Whisper 460 MB).")


if __name__ == "__main__":
    main()
