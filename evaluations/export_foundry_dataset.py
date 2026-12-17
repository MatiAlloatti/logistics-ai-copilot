import json

from pathlib import Path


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

output = BASE_PATH / "foundry_dataset.jsonl"

with output.open("w") as file:

    for result in results:

        if not result.get("answer"):
            continue

        case = cases[result["id"]]

        record = {
            "case_id": case["id"],
            "query": case["question"],
            "response": result["answer"],
            "ground_truth": "\n".join(
                case["expected_facts"]
            ),
        }

        file.write(
            json.dumps(
                record,
                ensure_ascii=False,
            ) + "\n"
        )

print(f"Dataset exported to: {output}")
