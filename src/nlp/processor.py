"""Titik masuk modul NLP: normalisasi -> intent -> entitas -> JSON terstruktur."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from src.nlp.entity_extractor import ExtractedEntities, extract_entities
from src.nlp.intent_classifier import IntentResult, classify_intent
from src.nlp.preprocessing import normalize_text, tokenize


@dataclass
class NLPResult:
    input_text: str
    normalized_text: str
    tokens: list[str]
    intent: str
    intent_confidence: float
    intent_signals: list[str]
    entities: ExtractedEntities
    processing_time_ms: int
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["entities"] = self.entities.to_dict()
        return data

    def to_parameters(self) -> dict[str, Any]:
        """Format JSON ringkas sesuai spesifikasi parameter pencarian."""
        e = self.entities
        return {
            "intent": self.intent,
            "intent_confidence": round(self.intent_confidence, 2),
            "job_title": e.job_title,
            "job_category": e.job_category,
            "province": e.province,
            "city": e.city,
            "region_cities": e.location.cities or None,
            "nationwide": e.location.nationwide,
            "skills": e.skills,
            "education_level": e.education_level,
            "experience_level": e.experience_level,
            "years_of_experience": e.years_of_experience,
            "employment_type": e.employment_type,
            "work_mode": e.work_mode,
            "minimum_salary": e.salary.minimum_salary,
            "maximum_salary": e.salary.maximum_salary,
            "salary_period": e.salary.salary_period,
            "salary_period_assumed": e.salary.period_assumed,
            "salary_basis": e.salary.salary_basis,
            "currency": e.salary.currency,
            "search_keywords": e.search_keywords,
            "missing_fields": e.missing_fields,
            "warnings": self.warnings,
        }


def process_command(text: str) -> NLPResult:
    """Memproses satu perintah pengguna menjadi intent dan parameter pencarian terstruktur."""
    t0 = time.perf_counter()
    raw = (text or "").strip()
    normalized = normalize_text(raw)
    tokens = tokenize(raw)
    intent: IntentResult = classify_intent(normalized)
    entities = extract_entities(normalized)
    warnings: list[str] = []
    if not raw:
        warnings.append("Perintah kosong.")
    if intent.intent == "search_job" and not entities.job_title and not entities.skills:
        warnings.append("Posisi pekerjaan tidak disebutkan; pencarian memakai kata kunci umum.")
    if intent.intent != "search_job" and raw:
        warnings.append("Perintah belum dikenali sebagai pencarian lowongan.")
    if entities.salary.currency and entities.salary.currency != "IDR":
        warnings.append(f"Gaji disebut dalam {entities.salary.currency}; tidak dikonversi ke Rupiah.")
    if entities.salary.salary_basis == "umr":
        warnings.append("Gaji UMR/UMK disimpan sebagai preferensi upah minimum wilayah, bukan nominal tetap.")
    elapsed = int((time.perf_counter() - t0) * 1000)
    return NLPResult(raw, normalized, tokens, intent.intent, intent.confidence, intent.matched_signals,
                     entities, elapsed, warnings)
