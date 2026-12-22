"""Menjalankan evaluasi kuantitatif seluruh modul dan menyimpan hasil ke tabel evaluation_results + logs/.

Contoh:
    python scripts/run_evaluation.py --modules nlp scraper
    python scripts/run_evaluation.py --modules speech --model small
    python scripts/run_evaluation.py --modules all
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import get_path  # noqa: E402
from src.database.repository import Repository  # noqa: E402
from src.utils.time_utils import iso_now  # noqa: E402

MODULES = ("nlp", "speech", "scraper", "recommendation")


def store(repo: Repository, module: str, result: dict, dataset_name: str) -> None:
    sample = result.get("sample_size")
    for key, value in result.items():
        if isinstance(value, (int, float)) and key not in ("sample_size",):
            repo.insert_evaluation(module, key, float(value), dataset_name, sample)
    if module == "nlp":
        for ent, m in result.get("per_entity", {}).items():
            for k in ("precision", "recall", "f1", "exact_match"):
                repo.insert_evaluation(module, f"{ent}_{k}", m[k], dataset_name, sample)
    if module == "recommendation":
        for grp in ("weighted", "baseline_tfidf"):
            for k, v in (result.get(grp) or {}).items():
                if v is not None:
                    repo.insert_evaluation(module, f"{grp}_{k}", v, dataset_name, sample)
    if module == "speech":
        for cond, m in result.get("per_condition", {}).items():
            repo.insert_evaluation(module, f"wer_{cond}", m["wer"], dataset_name, m["n"])
    repo.insert_evaluation(module, "status", None, dataset_name, sample, details={"status": result.get("status")})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--modules", nargs="+", default=["all"], choices=list(MODULES) + ["all"])
    parser.add_argument("--model", default=None, help="Ukuran model Whisper untuk evaluasi speech")
    parser.add_argument("--limit", type=int, default=None, help="Batas jumlah sampel audio")
    args = parser.parse_args()
    modules = MODULES if "all" in args.modules else args.modules
    repo = Repository()
    logs_dir = get_path("logs_dir")
    for module in modules:
        print(f"\n===== EVALUASI {module.upper()} =====")
        if module == "nlp":
            from src.evaluation.nlp_eval import evaluate_nlp
            result, ds = evaluate_nlp(), "nlp_test_commands.csv"
        elif module == "speech":
            from src.evaluation.speech_eval import evaluate_speech
            result, ds = evaluate_speech(model_size=args.model, limit=args.limit, progress=lambda m, f: print("  ", m)), "speech_references.csv"
        elif module == "scraper":
            from src.evaluation.scraper_eval import evaluate_scraper
            result, ds = evaluate_scraper(repo), "scraping_logs + jobs_raw.json"
        else:
            from src.evaluation.recommendation_eval import evaluate_recommendation
            result, ds = evaluate_recommendation(repo=repo), "relevance_labels.csv"
        summary = {k: v for k, v in result.items() if k not in ("details", "per_query")}
        print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
        out = logs_dir / f"evaluation_{module}_{iso_now().replace(':', '').replace('-', '')[:15]}.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"Detail disimpan: {out}")
        if result.get("status") == "Diuji":
            store(repo, module, result, ds)
            print("Hasil ringkas disimpan ke tabel evaluation_results.")
        else:
            print("Status: Belum diuji (dataset/audio belum tersedia).")


if __name__ == "__main__":
    main()
