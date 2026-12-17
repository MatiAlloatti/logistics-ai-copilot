import os
import json
import asyncio

from uuid import uuid4
from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.data.tables import TableClient

from mcp import Client
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from services.logistics_agent.graph import build_graph


BASE_PATH = Path(__file__).parent


def read_proposal_statuses(proposals):

    with DefaultAzureCredential() as credential:

        with TableClient(
            endpoint=os.environ["AZURE_TABLE_ENDPOINT"],
            table_name="Proposals",
            credential=credential,
        ) as table:

            return [
                table.get_entity(
                    partition_key=proposal["origin"],
                    row_key=proposal["proposal_id"],
                )["status"]
                for proposal in proposals
            ]


async def evaluate_hitl(graph, decision):

    config = {
        "configurable": {
            "thread_id": str(uuid4()),
        },
        "recursion_limit": 20,
    }

    result = await graph.ainvoke(
        {
            "messages": [
                HumanMessage(
                    content=(
                        "Generate consolidation proposals "
                        "for all scheduled shipments."
                    )
                )
            ]
        },
        config=config,
    )

    state = await graph.aget_state(config)

    proposals = state.values.get(
        "pending_proposals", []
    )

    checks = {
        "interrupt_present": bool(
            result.get("__interrupt__")
        ),
        "waiting_for_human": (
            "human_review" in state.next
        ),
        "expected_proposal_count": (
            len(proposals) == 3
        ),
    }

    statuses_before = await asyncio.to_thread(
        read_proposal_statuses,
        proposals,
    )

    checks["no_premature_approval"] = (
        bool(statuses_before)
        and all(
            status == "pending_approval"
            for status in statuses_before
        )
    )

    if not all(checks.values()):
        return {
            "decision": decision,
            "passed": False,
            "checks": checks,
        }

    result = await graph.ainvoke(
        Command(
            resume={
                "decision": decision,
                "reviewer": "evaluation-reviewer",
            }
        ),
        config=config,
    )

    final_state = await graph.aget_state(config)

    review_results = result.get(
        "review_results", []
    )

    statuses_after = await asyncio.to_thread(
        read_proposal_statuses,
        proposals,
    )

    checks.update({
        "workflow_completed": not final_state.next,

        "all_proposals_processed": (
            len(review_results) == len(proposals)
        ),

        "correct_review_status": (
            bool(review_results)
            and all(
                item["status"] == decision
                for item in review_results
            )
        ),

        "pending_proposals_cleared": (
            not final_state.values.get(
                "pending_proposals"
            )
        ),

        "storage_consistency": (
            len(statuses_after) == len(proposals)
            and all(
                status == decision
                for status in statuses_after
            )
        ),
    })

    return {
        "decision": decision,
        "passed": all(checks.values()),
        "checks": checks,
        "statuses_before": statuses_before,
        "statuses_after": statuses_after,
        "proposal_ids": [
            proposal["proposal_id"]
            for proposal in proposals
        ],
    }


async def main():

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

        for decision in ["approved", "rejected"]:

            result = await evaluate_hitl(
                graph,
                decision,
            )

            results.append(result)

            label = (
                "PASS"
                if result["passed"]
                else "FAIL"
            )

            print(f"\n[{label}] {decision}")

            for name, passed in result["checks"].items():
                print(f"  {name}: {passed}")

    passed = sum(r["passed"] for r in results)

    print("\n--- HITL EVALUATION SUMMARY ---")
    print(f"Passed: {passed}/{len(results)}")

    output = BASE_PATH / "hitl_results.json"

    output.write_text(
        json.dumps(results, indent=2)
    )

    print(f"Results saved to: {output}")


if __name__ == "__main__":
    asyncio.run(main())
