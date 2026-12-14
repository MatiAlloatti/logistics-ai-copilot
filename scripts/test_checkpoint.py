import asyncio
import json
import os
import sys

from langchain_core.messages import HumanMessage
from langgraph.types import Command
from mcp import Client

from services.logistics_agent.graph import build_graph
from services.logistics_agent.checkpoint import get_checkpointer


async def main():

    action = sys.argv[1]
    thread_id = sys.argv[2]

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 20,
    }

    url = os.getenv(
        "MCP_URL",
        "http://127.0.0.1:8000/mcp",
    )

    async with get_checkpointer() as checkpointer:

        async with Client(url) as client:

            graph = await build_graph(
                client,
                checkpointer=checkpointer,
            )

            if action == "start":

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

                interrupts = result.get("__interrupt__", [])

                for item in interrupts:
                    print(json.dumps(item.value, indent=2))

                print("THREAD ID:", thread_id)
                print("INTERRUPTED:", bool(interrupts))

            elif action == "resume":

                state = await graph.aget_state(config)

                if "human_review" not in state.next:
                    raise RuntimeError(
                        "No pending human review"
                    )

                result = await graph.ainvoke(
                    Command(
                        resume={
                            "decision": "approved",
                            "reviewer": "demo-reviewer",
                        }
                    ),
                    config=config,
                )

                print(json.dumps(
                    result["review_results"],
                    indent=2,
                ))

            else:
                raise ValueError("Use start or resume")


if __name__ == "__main__":
    asyncio.run(main())
