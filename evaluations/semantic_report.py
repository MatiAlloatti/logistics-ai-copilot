import json
import asyncio

from pathlib import Path
from statistics import mean

from .judge import judge_answer


BASE_PATH = Path(__file__).parent


async def main():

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

    judgments = []

    for result in results:

        case = cases[result["id"]]

        if not result.get("answer"):
            print(f"[SKIP] {result['id']}")
            continue

        judgment = await judge_answer(
            question=case["question"],
            answer=result["answer"],
            expected_facts=case["expected_facts"],
        )

        passed = (
            judgment["correctness"] >= 4
            and judgment["completeness"] >= 4
            and judgment["relevance"] >= 4
            and not judgment["missing_facts"]
            and not judgment["contradicted_facts"]
        )

        record = {
            "id": result["id"],
            "passed": passed,
            **judgment,
        }

        judgments.append(record)

        label = "PASS" if passed else "FAIL"

        print(f"\n[{label}] {result['id']}")

        for metric in [
            "correctness",
            "completeness",
            "relevance",
        ]:
            print(f"  {metric}: {judgment[metric]}/5")

        print(f"  Reasoning: {judgment['reasoning']}")
        print(f"  Missing: {judgment['missing_facts']}")
        print(f"  Contradicted: {judgment['contradicted_facts']}")

    print("\n--- SEMANTIC EVALUATION SUMMARY ---")

    passed = sum(j["passed"] for j in judgments)

    print(f"Passed: {passed}/{len(results)}")
    print(f"Evaluated: {len(judgments)}/{len(results)}")

    if judgments:
        for metric in [
            "correctness",
            "completeness",
            "relevance",
        ]:
            score = mean(
                j[metric] for j in judgments
            )

            print(f"{metric}: {score:.2f}/5")

    output = BASE_PATH / "semantic_results.json"

    output.write_text(
        json.dumps(
            judgments,
            indent=2,
            ensure_ascii=False,
        )
    )

    print(f"Results saved to: {output}")


if __name__ == "__main__":
    asyncio.run(main())
