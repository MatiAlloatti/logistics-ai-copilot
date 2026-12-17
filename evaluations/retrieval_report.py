import json

from pathlib import Path
from statistics import mean

from .metrics import retrieval_metrics


BASE_PATH = Path(__file__).parent

dataset = json.loads(
    (BASE_PATH / "dataset.json").read_text()
)

results = json.loads(
    (BASE_PATH / "results.json").read_text()
)

cases = {
    case["id"]: case
    for case in dataset
}


for k in [1, 2, 3]:

    scores = []

    print(f"\n--- RETRIEVAL METRICS @ {k} ---")

    for result in results:

        case = cases[result["id"]]
        relevant = case.get("required_sources", [])

        if not relevant or "retrieved_sources" not in result:
            continue

        metrics = retrieval_metrics(
            retrieved=result["retrieved_sources"],
            relevant=relevant,
            k=k,
        )

        scores.append(metrics)

        print(result["id"], metrics)

    if scores:
        print("\nAggregated metrics:")

        for metric in [
            "precision_at_k",
            "recall_at_k",
            "reciprocal_rank",
        ]:
            value = mean(
                score[metric]
                for score in scores
            )

            print(f"{metric}: {value:.4f}")
