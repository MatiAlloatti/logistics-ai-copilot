
import os
import json

from pathlib import Path
from statistics import mean
from datetime import datetime, timezone


BASE_PATH = Path(
    os.getenv(
        "EVALUATIONS_DIR",
        str(Path(__file__).resolve().parents[2] / "evaluations"),
    )
)


def load(name):
    path = BASE_PATH / name

    if not path.exists():
        return []

    return json.loads(path.read_text())


def summarize(results):
    return {
        "total": len(results),
        "passed": sum(
            result.get("passed") is True
            for result in results
        ),
    }


def average(results, key):
    values = [
        result[key]
        for result in results
        if isinstance(result.get(key), (int, float))
    ]

    return round(mean(values), 4) if values else None


def get_evaluation_report():

    dataset = load("dataset.json")
    deterministic = load("results.json")
    semantic = load("semantic_results.json")
    hitl = load("hitl_results.json")
    foundry = load("foundry_results.json")

    cases = {
        case["id"]: case
        for case in dataset
    }

    retrieval = []

    for k in [1, 2, 3]:

        precision = []
        recall = []
        reciprocal_ranks = []

        for result in deterministic:

            relevant = set(
                cases.get(result["id"], {}).get(
                    "required_sources", []
                )
            )

            if not relevant:
                continue

            retrieved = result.get(
                "retrieved_sources", []
            )[:k]

            hits = len(set(retrieved) & relevant)

            precision.append(hits / k)
            recall.append(hits / len(relevant))

            rank = next(
                (
                    1 / position
                    for position, source
                    in enumerate(retrieved, start=1)
                    if source in relevant
                ),
                0,
            )

            reciprocal_ranks.append(rank)

        if precision:
            retrieval.append({
                "k": k,
                "precision": round(mean(precision), 4),
                "recall": round(mean(recall), 4),
                "mrr": round(mean(reciprocal_ranks), 4),
            })

    native_metrics = []

    for name, key in [
        ("relevance", "relevance"),
        ("coherence", "coherence"),
        ("completeness", "response_completeness"),
    ]:

        scores = []

        for record in foundry:
            evaluation = record.get(name, {})

            score = evaluation.get(key)

            if isinstance(score, (int, float)):
                scores.append(score)

        native_metrics.append({
            "name": key,
            "score": round(mean(scores), 4) if scores else None,
            "evaluated": len(scores),
            "expected": len(dataset),
            "passed": sum(score >= 4 for score in scores),
        })

    semantic_by_id = {
        result["id"]: result
        for result in semantic
    }

    case_results = []

    for result in deterministic:

        judgment = semantic_by_id.get(result["id"], {})

        case_results.append({
            "id": result["id"],
            "category": result.get("category"),
            "deterministic_passed": result.get("passed"),
            "semantic_passed": judgment.get("passed"),
            "correctness": judgment.get("correctness"),
            "completeness": judgment.get("completeness"),
            "relevance": judgment.get("relevance"),
        })

    snapshot_path = BASE_PATH / "results.json"

    snapshot_at = (
        datetime.fromtimestamp(
            snapshot_path.stat().st_mtime,
            tz=timezone.utc,
        ).isoformat()
        if snapshot_path.exists()
        else None
    )

    return {
        "source": "Persisted evaluation results",
        "snapshot_at": snapshot_at,
        "dataset_size": len(dataset),
        "deterministic": summarize(deterministic),
        "semantic": {
            **summarize(semantic),
            "correctness": average(semantic, "correctness"),
            "completeness": average(semantic, "completeness"),
            "relevance": average(semantic, "relevance"),
        },
        "retrieval": retrieval,
        "hitl": {
            **summarize(hitl),
            "assertions_total": sum(
                len(result.get("checks", {}))
                for result in hitl
            ),
            "assertions_passed": sum(
                sum(
                    value is True
                    for value in result.get("checks", {}).values()
                )
                for result in hitl
            ),
        },
        "foundry": native_metrics,
        "cases": case_results,
    }

