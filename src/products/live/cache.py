"""Cache hasil provider live (SQLite terpisah dari products.db) dengan TTL dan batas jumlah entri."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.products.live.base import OK_STATUSES, ProviderResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_product_cache (
    cache_key   TEXT PRIMARY KEY,
    provider    TEXT NOT NULL,
    category    TEXT NOT NULL,
    keyword     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    payload     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_live_cache_expires ON live_product_cache(expires_at);
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LiveProductCache:
    def __init__(self, path: Path, ttl_minutes: int = 360, max_entries: int = 400) -> None:
        self.path = Path(path)
        self.ttl = timedelta(minutes=max(1, int(ttl_minutes)))
        self.max_entries = max(1, int(max_entries))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.executescript(SCHEMA)

    @staticmethod
    def key(provider: str, category: str, keyword: str) -> str:
        raw = f"{provider}|{category}|{keyword.strip().casefold()}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def get(self, provider: str, category: str, keyword: str) -> ProviderResult | None:
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute("SELECT payload, expires_at FROM live_product_cache WHERE cache_key = ?",
                               (self.key(provider, category, keyword),)).fetchone()
        if not row:
            return None
        if datetime.fromisoformat(row[1]) <= _now():
            return None
        result = ProviderResult.from_dict(json.loads(row[0]))
        result.from_cache = True
        return result

    def put(self, result: ProviderResult) -> bool:
        """Simpan hanya hasil yang berhasil/kosong; kegagalan tidak di-cache agar bisa dicoba ulang."""
        if result.status not in OK_STATUSES:
            return False
        now = _now()
        payload = json.dumps(result.to_dict(), ensure_ascii=False, default=str)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO live_product_cache VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self.key(result.provider, result.category, result.keyword), result.provider, result.category,
                 result.keyword, now.isoformat(), (now + self.ttl).isoformat(), payload),
            )
        self.prune()
        return True

    def prune(self) -> int:
        removed = 0
        with closing(sqlite3.connect(self.path)) as conn, conn:
            removed += conn.execute("DELETE FROM live_product_cache WHERE expires_at <= ?", (_now().isoformat(),)).rowcount
            total = conn.execute("SELECT COUNT(*) FROM live_product_cache").fetchone()[0]
            if total > self.max_entries:
                removed += conn.execute(
                    "DELETE FROM live_product_cache WHERE cache_key IN ("
                    "SELECT cache_key FROM live_product_cache ORDER BY fetched_at ASC LIMIT ?)",
                    (total - self.max_entries,),
                ).rowcount
        return removed

    def invalidate(self, provider: str, category: str, keyword: str) -> None:
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("DELETE FROM live_product_cache WHERE cache_key = ?", (self.key(provider, category, keyword),))

    def clear(self) -> int:
        with closing(sqlite3.connect(self.path)) as conn, conn:
            return conn.execute("DELETE FROM live_product_cache").rowcount

    def stats(self) -> dict:
        with closing(sqlite3.connect(self.path)) as conn:
            total, oldest, newest = conn.execute(
                "SELECT COUNT(*), MIN(fetched_at), MAX(fetched_at) FROM live_product_cache").fetchone()
            active = conn.execute("SELECT COUNT(*) FROM live_product_cache WHERE expires_at > ?",
                                  (_now().isoformat(),)).fetchone()[0]
        return {"path": str(self.path), "entries": int(total or 0), "active_entries": int(active or 0),
                "oldest": oldest, "newest": newest, "ttl_minutes": int(self.ttl.total_seconds() // 60),
                "max_entries": self.max_entries, "size_bytes": self.path.stat().st_size if self.path.exists() else 0}
