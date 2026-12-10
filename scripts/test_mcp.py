import asyncio

from mcp import Client


async def main():
    async with Client(
        "http://127.0.0.1:8000/mcp"
    ) as client:

        tools = await client.list_tools()

        print("\nAVAILABLE TOOLS:")
        for tool in tools.tools:
            print(tool.model_dump_json(indent=2))

        result = await client.call_tool(
            "get_shipments",
            arguments={},
        )

        print("\nSHIPMENTS:")
        print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
