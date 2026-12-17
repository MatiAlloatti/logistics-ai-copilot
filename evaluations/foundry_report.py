import os
import json
import time
from statistics import mean

from pathlib import Path

from azure.identity import DefaultAzureCredential

from azure.ai.evaluation import (
    evaluate,
    RelevanceEvaluator,
    CoherenceEvaluator,
    ResponseCompletenessEvaluator,
)


BASE_PATH = Path(__file__).parent

credential = DefaultAzureCredential()

model_config = {
    "azure_endpoint": (
        os.environ["AZURE_OPENAI_BASE_URL"]
        .split("/openai/")[0]
    ),
    "azure_deployment": "logistics-chat",
    "api_version": "2024-10-21",
}


evaluators = {
    "relevance": RelevanceEvaluator(
        model_config=model_config,
        credential=credential,
        threshold=4,
    ),
    "coherence": CoherenceEvaluator(
        model_config=model_config,
        credential=credential,
        threshold=4,
    ),
    "completeness": ResponseCompletenessEvaluator(
        model_config=model_config,
        credential=credential,
        threshold=4,
    ),
}


dataset = [
    json.loads(line)
    for line in (
        BASE_PATH / "foundry_dataset.jsonl"
    ).read_text().splitlines()
    if line.strip()
]

results = []

for case in dataset:

    record = {
        "case_id": case["case_id"],
    }

    for name, evaluator in evaluators.items():

        print(
            f"Evaluating {case['case_id']} "
            f"with {name}...",
            flush=True,
        )

        params = {
            "query": case["query"],
            "response": case["response"],
        }

        if name == "completeness":
            params["ground_truth"] = case["ground_truth"]

        try:
            score = evaluator(**params)

            record[name] = score

            print(json.dumps(
                score,
                indent=2,
                default=str,
            ))

        except Exception as exc:
            record[name] = {
                "error": str(exc),
            }

            print(f"ERROR: {exc}")

        time.sleep(10)

    results.append(record)

    # Persist partial results after each case
    (BASE_PATH / "foundry_results.json").write_text(
        json.dumps(
            results,
            indent=2,
            default=str,
        )
    )

print("\n--- AZURE AI EVALUATION SUMMARY ---")

for name in evaluators:
    print(f"\n{name}:")

    for result in results:
        print(result["case_id"], result.get(name))


