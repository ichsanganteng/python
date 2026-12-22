"""Konfigurasi pytest: database sementara agar pengujian tidak menyentuh data/voicejob.db."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def tmp_repo(tmp_path):
    from src.database.repository import Repository

    return Repository(db_path=tmp_path / "test.db")


@pytest.fixture
def fixture_html():
    def _load(name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    return _load
