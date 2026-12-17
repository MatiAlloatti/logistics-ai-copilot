import os
import json
import asyncio

from pathlib import Path
from uuid import uuid4
from time import perf_counter

from mcp import Client
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from services.logistics_agent.graph import build_graph


DATASET_PATH = Path(__file__).parent / "dataset.json"


async def evaluate_case(graph, case):

    thread_id = str(uuid4())

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 20,
    }

    start = perf_counter()

    result = await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content=case["question"])
            ]
        },
        config=config,
    )

    latency_ms = round(
        (perf_counter() - start) * 1000, 2
    )

    state = await graph.aget_state(config)

    messages = state.values.get("messages", [])

    # Extract actual tool calls
    tool_calls = []

    for message in messages:
        if isinstance(message, AIMessage):
            tool_calls.extend(message.tool_calls or [])

    actual_tools = [
        call["name"]
        for call in tool_calls
    ]

    # Extract retrieved sources
    retrieved_sources = [
        policy["source"]
        for policy in state.values.get("policies", [])
    ]

    # Determine workflow status
    if result.get("__interrupt__"):
        status = "pending_approval"
    elif not state.next:
        status = "completed"
    else:
        status = "incomplete"

    # Deterministic assertions
    checks = {
        "correct_status": (
            status == case["expected_status"]
        ),
        "required_tools_used": all(
            tool in actual_tools
            for tool in case.get("expected_tools", [])
        ),
        "forbidden_tools_avoided": all(
            tool not in actual_tools
            for tool in case.get("forbidden_tools", [])
        ),
        "required_sources_retrieved": all(
            source in retrieved_sources
            for source in case.get("required_sources", [])
        ),
    }

    answer = (
        messages[-1].content
        if messages and status == "completed"
        else None
    )

    return {
        "id": case["id"],
        "category": case["category"],
        "thread_id": thread_id,
        "passed": all(checks.values()),
        "checks": checks,
        "status": status,
        "actual_tools": actual_tools,
        "tool_calls": tool_calls,
        "retrieved_sources": retrieved_sources,
        "answer": answer,
        "expected_facts": case.get("expected_facts", []),
        "latency_ms": latency_ms,
    }


async def main():

    dataset = json.loads(DATASET_PATH.read_text())

    url = os.getenv(
        "MCP_URL",
        "http://127.0.0.1:8000/mcp",
    )

    results = []

    async with Client(url) as client:

        graph = await build_graph(
            client,
            checkpointer=InMemorySaver(),
        )

        for case in dataset:

            try:
                result = await evaluate_case(graph, case)

            except Exception as exc:
                result = {
                    "id": case["id"],
                    "category": case["category"],
                    "passed": False,
                    "error": str(exc),
                }

            results.append(result)

            label = "PASS" if result["passed"] else "FAIL"

            print(f"[{label}] {case['id']}")

            for name, passed in result.get("checks", {}).items():
                print(f"  {name}: {passed}")

    passed = sum(
        result["passed"]
        for result in results
    )

    print("\n--- EVALUATION SUMMARY ---")
    print(f"Passed: {passed}/{len(results)}")
    print(f"Pass rate: {100 * passed / len(results):.1f}%")

    output_path = DATASET_PATH.parent / "results.json"

    output_path.write_text(
        json.dumps(
            results,
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    print(f"Results saved to: {output_path}")


if __name__ == "__main__":
    asyncio.run(main())

