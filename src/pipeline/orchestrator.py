"""Orkestrator pipeline end-to-end VoiceJob AI.

Suara/teks -> Speech Recognition -> NLP -> (Web Scraping live | dataset offline) -> Data Cleaning
-> SQLite -> Recommendation Engine (TF-IDF + Cosine + Weighted Scoring) -> hasil untuk dashboard.
Setiap tahap mencatat durasi dan status; kegagalan satu sumber tidak menghentikan pipeline.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from src.config import load_settings
from src.database.repository import Repository
from src.nlp.processor import NLPResult, process_command
from src.perception.speech_recognition import SpeechRecognizer, TranscriptionResult
from src.recommendation.ranking import RankingResult, rank_jobs
from src.scraper.adapters.dealls_adapter import DeallsAdapter
from src.scraper.adapters.jooble_adapter import JoobleAdapter
from src.scraper.adapters.kalibrr_adapter import KalibrrAdapter
from src.scraper.adapters.karirhub_adapter import KarirhubAdapter
from src.scraper.adapters.lokerindonesia_adapter import LokerIndonesiaAdapter
from src.scraper.adapters.remotive_adapter import RemotiveAdapter
from src.scraper.base_scraper import BaseScraper, ScrapeResult, scraping_log_fields
from src.scraper.data_cleaner import QualityReport, clean_records
from src.scraper.exporter import save_cleaned, save_quality_report, save_raw
from src.utils.logging_config import get_logger

logger = get_logger("pipeline")

ADAPTERS: dict[str, type[BaseScraper]] = {
    "kalibrr": KalibrrAdapter,
    "lokerindonesia": LokerIndonesiaAdapter,
    "dealls": DeallsAdapter,
    "jooble": JoobleAdapter,  # API resmi; aktif hanya bila VOICEJOB_JOOBLE_API_KEY terisi
    "karirhub": KarirhubAdapter,  # portal resmi Kemnaker: daftar terbaru + detail (ditambahkan 18 Des 2026)
    "remotive": RemotiveAdapter,  # API resmi; remote internasional yang terbuka untuk Indonesia (opsional)
}
ProgressFn = Callable[[str, float], None]


@dataclass
class StageTiming:
    stage: str
    duration_ms: int
    status: str
    detail: str | None = None


@dataclass
class PipelineResult:
    input_mode: str
    raw_text: str
    data_mode: str
    transcription: TranscriptionResult | None
    nlp: NLPResult | None
    scrape_results: list[ScrapeResult]
    quality_report: QualityReport | None
    ranking: RankingResult | None
    search_id: int | None
    transcription_id: int | None
    nlp_id: int | None
    stages: list[StageTiming] = field(default_factory=list)
    total_candidates: int = 0
    status: str = "success"
    error_message: str | None = None
    total_time_ms: int = 0
    sources_used: list[str] = field(default_factory=list)
    offline_last_scraped: str | None = None
    live_fetched_count: int = 0        # lowongan bersih yang benar-benar diambil online pada pencarian ini
    live_fallback: bool = False        # True bila mode live tidak menghasilkan lowongan baru dan kandidat berasal dari DB

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_mode": self.input_mode, "raw_text": self.raw_text, "data_mode": self.data_mode,
            "transcription": self.transcription.to_dict() if self.transcription else None,
            "nlp": self.nlp.to_parameters() if self.nlp else None,
            "scrape_results": [s.to_log_dict() for s in self.scrape_results],
            "quality_report": self.quality_report.to_dict() if self.quality_report else None,
            "search_id": self.search_id, "stages": [asdict(s) for s in self.stages],
            "total_candidates": self.total_candidates, "status": self.status, "error_message": self.error_message,
            "total_time_ms": self.total_time_ms, "sources_used": self.sources_used,
            "live_fetched_count": self.live_fetched_count, "live_fallback": self.live_fallback,
        }


class VoiceJobPipeline:
    def __init__(self, repository: Repository | None = None, recognizer: SpeechRecognizer | None = None) -> None:
        self.settings = load_settings()
        self.repo = repository or Repository()
        self.recognizer = recognizer

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _timed(stages: list[StageTiming], name: str, fn: Callable[[], Any], detail_fn=None) -> Any:
        t0 = time.perf_counter()
        status = "success"
        try:
            out = fn()
            return out
        except Exception:
            status = "error"
            raise
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            stages.append(StageTiming(name, ms, status))

    # -------------------------------------------------------------- stages
    def transcribe(self, audio_bytes: bytes, file_name: str | None, input_type: str) -> tuple[TranscriptionResult, int]:
        if self.recognizer is None:
            self.recognizer = SpeechRecognizer()
        result = self.recognizer.transcribe_bytes(audio_bytes, file_name)
        tid = self.repo.insert_transcription(
            input_type=input_type, file_name=file_name, duration_sec=result.duration_sec,
            model_name=result.model_name, language=result.language, transcript=result.text or None,
            processing_time_ms=result.processing_time_ms, status=result.status, error_message=result.error_message,
        )
        return result, tid

    def analyze(self, text: str, transcription_id: int | None = None) -> tuple[NLPResult, int]:
        nlp = process_command(text)
        nid = self.repo.insert_nlp_result(
            transcription_id=transcription_id, input_text=text, intent=nlp.intent,
            intent_confidence=nlp.intent_confidence, entities_json=nlp.to_parameters(),
            processing_time_ms=nlp.processing_time_ms,
        )
        return nlp, nid

    def scrape(self, keywords: list[str], location: str | None, sources: list[str], max_pages: int | None,
               progress: ProgressFn | None = None) -> tuple[list[dict[str, Any]], list[ScrapeResult]]:
        raw: list[dict[str, Any]] = []
        results: list[ScrapeResult] = []
        total = max(1, len(sources) * len(keywords))
        done = 0
        skip_days = int(self.settings["scraper"].get("skip_known_days", 0) or 0)
        known_urls = self.repo.recent_job_urls(skip_days) if skip_days > 0 else set()
        for source in sources:
            adapter_cls = ADAPTERS.get(source)
            if adapter_cls is None:
                logger.warning("Adapter tidak dikenal: %s", source)
                continue
            adapter = adapter_cls(max_pages=max_pages, skip_urls=known_urls)
            for kw in keywords:
                if progress:
                    progress(f"Scraping {adapter.source_name} untuk '{kw}'", 0.3 + 0.3 * done / total)
                res = adapter.search(kw, location=location,
                                     progress=(lambda msg: progress(msg, 0.3 + 0.3 * done / total)) if progress else None)
                results.append(res)
                raw.extend(res.records)
                done += 1
                self.repo.insert_scraping_log(**scraping_log_fields(res))
        return raw, results

    # ---------------------------------------------------------------- run
    def run(self, text: str | None = None, audio_bytes: bytes | None = None, file_name: str | None = None,
            input_mode: str = "text", data_mode: str = "live", sources: list[str] | None = None,
            max_pages: int | None = None, hard_filters: dict[str, bool] | None = None,
            exclude_expired: bool = True, progress: ProgressFn | None = None,
            corrected_text: str | None = None, transcription_id: int | None = None,
            transcription: TranscriptionResult | None = None) -> PipelineResult:
        """Menjalankan pipeline lengkap. input_mode: voice / upload / text. data_mode: live / offline.

        transcription_id/transcription: dipakai bila audio sudah ditranskripsi lebih dulu oleh UI (langkah 1),
        sehingga riwayat pencarian tetap tertaut ke baris speech_transcriptions tanpa memproses audio ulang.
        """
        t_start = time.perf_counter()
        stages: list[StageTiming] = []
        sources = sources or list(self.settings["scraper"]["default_sources"])
        result = PipelineResult(input_mode=input_mode, raw_text=text or "", data_mode=data_mode,
                                transcription=transcription, nlp=None, scrape_results=[], quality_report=None,
                                ranking=None, search_id=None, transcription_id=transcription_id, nlp_id=None,
                                stages=stages, sources_used=sources)

        def report(msg: str, frac: float) -> None:
            if progress:
                progress(msg, min(1.0, max(0.0, frac)))

        try:
            # 1. Speech Recognition
            if audio_bytes is not None:
                report("Mentranskripsi suara…", 0.05)
                tr, tid = self._timed(stages, "speech_recognition",
                                      lambda: self.transcribe(audio_bytes, file_name, input_mode))
                result.transcription, result.transcription_id = tr, tid
                if tr.status != "success":
                    result.status = "error"
                    result.error_message = tr.error_message or "Transkripsi gagal."
                    result.total_time_ms = int((time.perf_counter() - t_start) * 1000)
                    self._save_search(result, 0)
                    return result
                text = corrected_text or tr.text
                if corrected_text and corrected_text != tr.text:
                    self.repo.update_transcription_correction(tid, corrected_text)
                result.raw_text = text
            if not text or not text.strip():
                result.status = "error"
                result.error_message = "Tidak ada teks perintah untuk diproses."
                result.total_time_ms = int((time.perf_counter() - t_start) * 1000)
                return result

            # 2. NLP
            report("Memahami perintah (NLP)…", 0.2)
            nlp, nid = self._timed(stages, "nlp", lambda: self.analyze(text, result.transcription_id))
            result.nlp, result.nlp_id = nlp, nid
            if nlp.intent != "search_job":
                result.status = "no_search_intent"
                result.error_message = "Perintah tidak dikenali sebagai pencarian lowongan."
                result.total_time_ms = int((time.perf_counter() - t_start) * 1000)
                self._save_search(result, 0)
                return result

            ent = nlp.entities
            keywords = ent.search_keywords[:2] if ent.search_keywords else ["lowongan"]
            location_hint = ent.city or ent.province

            # 3. Web Scraping (live) atau dataset offline
            jobs: list[dict[str, Any]]
            if data_mode == "live":
                report("Mengambil lowongan dari sumber (scraping)…", 0.3)
                raw, scrape_results = self._timed(
                    stages, "web_scraping", lambda: self.scrape(keywords, location_hint, sources, max_pages, report))
                result.scrape_results = scrape_results
                # 4. Simpan raw, 5. cleaning, 6. simpan cleaned + SQLite
                if raw:
                    report("Menyimpan dataset mentah…", 0.62)
                    self._timed(stages, "save_raw", lambda: save_raw(raw))
                    report("Membersihkan dan menormalisasi data…", 0.66)
                    cleaned, qreport = self._timed(stages, "data_cleaning", lambda: clean_records(raw))
                    result.quality_report = qreport
                    save_quality_report(qreport.to_dict())
                    report("Menyimpan ke SQLite…", 0.72)
                    self._timed(stages, "save_cleaned", lambda: (save_cleaned(cleaned), self.repo.upsert_jobs(cleaned, "live")))
                    result.live_fetched_count = len(cleaned)
                    from src.utils import db_sync

                    db_sync.schedule_upload()
                else:
                    result.quality_report = QualityReport()
                all_failed = scrape_results and all(r.status == "failed" for r in scrape_results)
                # Kandidat: hasil live + lowongan relevan yang sudah ada di database (diberi label sumber data)
                db_jobs = self.repo.fetch_jobs(include_expired=not exclude_expired)
                jobs = db_jobs
                # Transparansi: bila scraping tidak menghasilkan lowongan baru, kandidat seluruhnya dari DB tersimpan.
                result.live_fallback = result.live_fetched_count == 0 and bool(jobs)
                if all_failed and not jobs:
                    result.status = "scrape_failed"
                    result.error_message = "; ".join(r.error_message or "gagal" for r in scrape_results)
            else:
                report("Memuat dataset offline dari SQLite…", 0.4)
                jobs = self._timed(stages, "load_offline", lambda: self.repo.fetch_jobs(include_expired=not exclude_expired))
                stats = self.repo.dashboard_stats()
                result.offline_last_scraped = stats.get("last_scraped_at")
                if not jobs:
                    result.status = "no_offline_data"
                    result.error_message = "Dataset offline kosong. Jalankan scraper terlebih dahulu."

            # 7. Recommendation & ranking
            if jobs:
                report("Menghitung relevansi dan peringkat…", 0.8)
                ranking = self._timed(stages, "recommendation",
                                      lambda: rank_jobs(ent, jobs, hard_filters=hard_filters, exclude_expired=exclude_expired))
                result.ranking = ranking
                result.total_candidates = ranking.total_candidates
            result.total_time_ms = int((time.perf_counter() - t_start) * 1000)
            # 8. Riwayat + rekomendasi ke database
            report("Menyimpan riwayat pencarian…", 0.95)
            self._save_search(result, len(result.ranking.ranked) if result.ranking else 0)
            report("Selesai", 1.0)
            return result
        except Exception as exc:
            logger.exception("Pipeline gagal")
            result.status = "error"
            result.error_message = f"{exc.__class__.__name__}: {exc}"
            result.total_time_ms = int((time.perf_counter() - t_start) * 1000)
            try:
                self._save_search(result, 0)
            except Exception:
                pass
            return result

    def _save_search(self, result: PipelineResult, total_results: int) -> None:
        sid = self.repo.insert_search(
            input_mode=result.input_mode, raw_text=result.raw_text or "", transcription_id=result.transcription_id,
            nlp_id=result.nlp_id, data_mode=result.data_mode, sources_used=result.sources_used,
            total_candidates=result.total_candidates, total_results=total_results,
            processing_time_ms=result.total_time_ms, status=result.status, error_message=result.error_message,
        )
        result.search_id = sid
        if result.ranking and result.ranking.ranked:
            top_k = int(self.settings["recommendation"]["top_k"])
            records = []
            for r in result.ranking.ranked[: max(top_k, 20)]:
                rec = r.to_record()
                rec["final_score"] = r.final_score
                records.append(rec)
            self.repo.insert_recommendations(sid, records)
