import asyncio
import json
import os
import uuid

from langchain_core.messages import HumanMessage
from langgraph.types import Command
from mcp import Client

from services.logistics_agent.graph import build_graph


async def main():

    url = os.getenv(
        "MCP_URL",
        "http://127.0.0.1:8000/mcp",
    )

    async with Client(url) as client:

        graph = await build_graph(client)

        config = {
            "configurable": {
                "thread_id": str(uuid.uuid4())
            },
            "recursion_limit": 20,
        }

        result = await graph.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content=(
                            "Generate consolidation "
                            "proposals for all "
                            "scheduled shipments."
                        )
                    )
                ]
            },
            config=config,
        )

        if "__interrupt__" not in result:
            print("No human review requested")
            return

        review = result["__interrupt__"][0].value

        print("\nHUMAN REVIEW REQUIRED:\n")
        print(json.dumps(review, indent=2))

        while True:
            decision = input(
                "\nApprove or reject? (a/r): "
            ).strip().lower()

            if decision in {"a", "r"}:
                break

        result = await graph.ainvoke(
            Command(
                resume={
                    "decision": (
                        "approved"
                        if decision == "a"
                        else "rejected"
                    ),
                    "reviewer": "demo-reviewer",
                }
            ),
            config=config,
        )

        print("\nWORKFLOW COMPLETED:\n")
        print(json.dumps(
            result["review_results"],
            indent=2,
        ))


if __name__ == "__main__":
    asyncio.run(main())
