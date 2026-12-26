"""Klien HTTP untuk scraper: timeout, rate limiting, retry dengan exponential backoff, logging."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from src.config import load_settings
from src.utils.logging_config import get_logger

logger = get_logger("scraper.http")

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ScraperNetworkError(RuntimeError):
    """Permintaan gagal setelah seluruh percobaan ulang (jaringan terputus, timeout, server error)."""


class ScraperBlockedError(RuntimeError):
    """Server menolak akses (403/401). Tidak boleh dilewati dengan cara apa pun."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class ScraperRateLimitedError(RuntimeError):
    """Server meminta klien menunggu sebelum mengirim permintaan berikutnya."""


def retry_after_seconds(value: str | None) -> float:
    if value and value.isascii() and value.isdecimal() and len(value) < 12:
        return float(value)
    if value:
        try:
            until = parsedate_to_datetime(value)
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            return max(0, (until - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            pass
    return 60


@dataclass
class RequestStats:
    requests_made: int = 0
    requests_success: int = 0
    response_times_ms: list[float] = field(default_factory=list)

    @property
    def avg_response_ms(self) -> float | None:
        return round(sum(self.response_times_ms) / len(self.response_times_ms), 1) if self.response_times_ms else None


class HttpClient:
    """Pembungkus requests.Session dengan jeda antar-permintaan dan percobaan ulang terbatas."""

    def __init__(self, rate_limit_sec: float | None = None, timeout_sec: float | None = None,
                 max_retries: int | None = None, backoff_factor: float | None = None,
                 user_agent: str | None = None, stop_on_rate_limit: bool = False) -> None:
        cfg = load_settings()["scraper"]
        self.rate_limit_sec = float(cfg["rate_limit_sec"] if rate_limit_sec is None else rate_limit_sec)
        self.timeout_sec = float(cfg["request_timeout_sec"] if timeout_sec is None else timeout_sec)
        self.max_retries = int(cfg["max_retries"] if max_retries is None else max_retries)
        self.backoff_factor = float(cfg["backoff_factor"] if backoff_factor is None else backoff_factor)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent or cfg["user_agent"],
            "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        })
        self.stats = RequestStats()
        self._last_request_at = 0.0
        self.stop_on_rate_limit = stop_on_rate_limit
        self._retry_at = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.rate_limit_sec:
            time.sleep(self.rate_limit_sec - elapsed)

    def get(self, url: str, params: dict | None = None, *, allow_redirects: bool = True) -> requests.Response:
        """GET dengan retry. Melempar ScraperBlockedError (403/401) atau ScraperNetworkError."""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            if time.monotonic() < self._retry_at:
                raise ScraperRateLimitedError("Menunggu sesuai batas laju sumber (HTTP 429).")
            self._respect_rate_limit()
            self.stats.requests_made += 1
            t0 = time.perf_counter()
            try:
                request_options = {} if allow_redirects else {"allow_redirects": False}
                resp = self.session.get(url, params=params, timeout=self.timeout_sec, **request_options)
                self._last_request_at = time.monotonic()
                elapsed_ms = (time.perf_counter() - t0) * 1000
                if not allow_redirects and 300 <= resp.status_code < 400:
                    raise requests.HTTPError("Redirect tidak diizinkan untuk sumber ini.", response=resp)
                if resp.status_code in (401, 403):
                    logger.warning("Akses ditolak %s untuk %s", resp.status_code, url)
                    raise ScraperBlockedError(f"Akses ditolak oleh server (HTTP {resp.status_code}).",
                                              status_code=resp.status_code)
                if resp.status_code == 429 and self.stop_on_rate_limit:
                    self._retry_at = time.monotonic() + max(self.rate_limit_sec, retry_after_seconds(resp.headers.get("Retry-After")))
                    raise ScraperRateLimitedError("Sumber membatasi laju permintaan (HTTP 429).")
                if resp.status_code in RETRYABLE_STATUS:
                    raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
                resp.raise_for_status()
                self.stats.requests_success += 1
                self.stats.response_times_ms.append(elapsed_ms)
                logger.info("GET %s -> %s (%.0f ms)", url, resp.status_code, elapsed_ms)
                return resp
            except ScraperBlockedError:
                raise
            except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
                last_error = exc
                self._last_request_at = time.monotonic()
                wait = self.backoff_factor ** (attempt - 1)
                logger.warning("Percobaan %d/%d gagal untuk %s: %s. Menunggu %.1fs",
                               attempt, self.max_retries, url, exc.__class__.__name__, wait)
                if attempt < self.max_retries:
                    time.sleep(wait)
        raise ScraperNetworkError(
            f"Permintaan gagal setelah {self.max_retries} percobaan: {last_error.__class__.__name__ if last_error else 'unknown'}"
        ) from last_error
