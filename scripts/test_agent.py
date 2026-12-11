import sys
import asyncio

from services.logistics_agent.graph import run_agent


async def main():

    question = " ".join(sys.argv[1:]) or (
        "Which scheduled shipments could be "
        "consolidated according to our policies? "
        "Generate consolidation proposals and "
        "explain the estimated savings."
    )

    print("QUESTION:", question)

    answer = await run_agent(question)

    print("\nFINAL ANSWER:\n")
    print(answer)


if __name__ == "__main__":
    asyncio.run(main())
