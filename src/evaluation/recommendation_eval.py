"""Evaluasi Recommendation Engine: Precision@K, Recall@K, NDCG@K, waktu proses, perbandingan baseline.

Dataset relevansi berlabel manual:
- data/test_dataset/relevance_queries.csv : query_id, command
- data/test_dataset/relevance_labels.csv  : query_id, job_id, relevance (0 = tidak relevan, 1 = relevan, 2 = sangat relevan)
Hanya pasangan (query, job) yang diberi label yang dinilai. Recall@K dihitung terhadap seluruh job berlabel
relevan untuk query tersebut (asumsi: seluruh kandidat relevan telah dilabeli oleh anotator).
Baseline = peringkat TF-IDF + cosine similarity murni tanpa pembobotan kriteria.
"""
from __future__ import annotations

import csv
import math
import time
from pathlib import Path
from typing import Any

from src.config import get_path
from src.database.repository import Repository
from src.nlp.processor import process_command
from src.recommendation.ranking import rank_jobs


def _read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def precision_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float:
    top = ranked_ids[:k]
    return sum(1 for j in top if j in relevant) / k if k else 0.0


def recall_at_k(ranked_ids: list[str], relevant: set[str], k: int) -> float | None:
    if not relevant:
        return None
    return sum(1 for j in ranked_ids[:k] if j in relevant) / len(relevant)


def ndcg_at_k(ranked_ids: list[str], gains: dict[str, float], k: int) -> float | None:
    if not gains:
        return None
    dcg = sum(gains.get(j, 0.0) / math.log2(i + 2) for i, j in enumerate(ranked_ids[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    return dcg / idcg if idcg else None


def evaluate_recommendation(k_values: tuple[int, ...] = (5, 10), repo: Repository | None = None,
                            dataset_dir: Path | None = None) -> dict[str, Any]:
    dataset_dir = dataset_dir or get_path("test_dataset_dir")
    queries = _read_csv(dataset_dir / "relevance_queries.csv")
    labels = _read_csv(dataset_dir / "relevance_labels.csv")
    if not queries or not labels:
        return {"status": "Belum diuji", "sample_size": 0,
                "note": "Isi relevance_queries.csv dan relevance_labels.csv dengan label manual."}
    repo = repo or Repository()
    by_query: dict[str, dict[str, float]] = {}
    for row in labels:
        try:
            rel = float(row["relevance"])
        except (ValueError, KeyError):
            continue
        by_query.setdefault(row["query_id"], {})[row["job_id"]] = rel
    all_job_ids = sorted({j for g in by_query.values() for j in g})
    jobs = repo.fetch_jobs_by_ids(all_job_ids)
    if not jobs:
        return {"status": "Belum diuji", "sample_size": 0, "note": "job_id pada label tidak ditemukan di database."}
    job_pool = {j["job_id"]: j for j in jobs}
    per_query = []
    agg = {f"{m}@{k}": [] for k in k_values for m in ("precision", "recall", "ndcg")}
    agg_base = {f"{m}@{k}": [] for k in k_values for m in ("precision", "recall", "ndcg")}
    times = []
    for q in queries:
        qid = q["query_id"]
        gains = by_query.get(qid)
        if not gains:
            continue
        candidates = [job_pool[j] for j in gains if j in job_pool]
        if not candidates:
            continue
        nlp = process_command(q["command"])
        t0 = time.perf_counter()
        ranking = rank_jobs(nlp.entities, candidates, exclude_expired=False)
        elapsed = (time.perf_counter() - t0) * 1000
        times.append(elapsed)
        weighted_ids = [r.scored.job["job_id"] for r in ranking.ranked] + [s.job["job_id"] for s in ranking.excluded_by_filter]
        baseline_ids = ranking.baseline_order
        relevant = {j for j, g in gains.items() if g >= 1}
        row = {"query_id": qid, "command": q["command"], "n_candidates": len(candidates), "n_relevant": len(relevant),
               "time_ms": round(elapsed, 1), "weighted": {}, "baseline": {}}
        for k in k_values:
            for name, ids, store in (("weighted", weighted_ids, agg), ("baseline", baseline_ids, agg_base)):
                p = precision_at_k(ids, relevant, k)
                r = recall_at_k(ids, relevant, k)
                n = ndcg_at_k(ids, gains, k)
                row[name][f"precision@{k}"] = round(p, 4)
                row[name][f"recall@{k}"] = round(r, 4) if r is not None else None
                row[name][f"ndcg@{k}"] = round(n, 4) if n is not None else None
                store[f"precision@{k}"].append(p)
                if r is not None:
                    store[f"recall@{k}"].append(r)
                if n is not None:
                    store[f"ndcg@{k}"].append(n)
        per_query.append(row)
    if not per_query:
        return {"status": "Belum diuji", "sample_size": 0, "note": "Tidak ada query dengan label yang cocok."}

    def mean(values: list[float]) -> float | None:
        return round(sum(values) / len(values), 4) if values else None

    return {
        "status": "Diuji",
        "sample_size": len(per_query),
        "labeled_pairs": sum(len(g) for g in by_query.values()),
        "weighted": {m: mean(v) for m, v in agg.items()},
        "baseline_tfidf": {m: mean(v) for m, v in agg_base.items()},
        "avg_processing_time_ms": round(sum(times) / len(times), 1) if times else None,
        "per_query": per_query,
    }
