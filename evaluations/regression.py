import json
import sys

from pathlib import Path
from statistics import mean

from .metrics import retrieval_metrics


BASE = Path(__file__).parent


def load(name):
    return json.loads((BASE / name).read_text())


dataset = load("dataset.json")
deterministic = load("results.json")
semantic = load("semantic_results.json")
hitl = load("hitl_results.json")

cases = {case["id"]: case for case in dataset}
expected_ids = set(cases)


def complete_suite(results):
    return (
        len(results) == len(expected_ids)
        and {r["id"] for r in results} == expected_ids
    )


retrieval = []

for result in deterministic:
    relevant = cases[result["id"]].get(
        "required_sources", []
    )

    if relevant:
        retrieval.append(
            retrieval_metrics(
                result.get("retrieved_sources", []),
                relevant,
                k=1,
            )
        )


checks = {
    "deterministic_pass_rate": (
        complete_suite(deterministic)
        and all(r["passed"] for r in deterministic)
    ),
    "semantic_pass_rate": (
        complete_suite(semantic)
        and all(r["passed"] for r in semantic)
    ),
    "semantic_correctness": (
        bool(semantic)
        and mean(r["correctness"] for r in semantic) >= 4.5
    ),
    "retrieval_recall_at_1": (
        bool(retrieval)
        and mean(
            r["recall_at_k"] for r in retrieval
        ) >= 0.9
    ),
    "hitl_pass_rate": (
        len(hitl) == 2
        and {r["decision"] for r in hitl}
        == {"approved", "rejected"}
        and all(r["passed"] for r in hitl)
    ),
}

print("\n--- REGRESSION QUALITY GATE ---")

for name, passed in checks.items():
    label = "PASS" if passed else "FAIL"
    print(f"[{label}] {name}")

passed = all(checks.values())

print(
    "\nRELEASE GATE: "
    + ("PASSED" if passed else "FAILED")
)

sys.exit(0 if passed else 1)
