import asyncio
import os
import json

from mcp import Client


async def main():
    url = os.getenv(
        "MCP_URL",
        "http://127.0.0.1:8000/mcp",
    )

    async with Client(url) as client:

        tools = await client.list_tools()

        print("AVAILABLE TOOLS:")
        for tool in tools.tools:
            print("-", tool.name)

        for tool_name in [
            "get_shipments",
            "propose_consolidation",
        ]:
            result = await client.call_tool(
                tool_name,
                arguments={},
            )

            print(f"\n{tool_name.upper()}:")

            if result.is_error:
                raise RuntimeError(str(result.content))

            print(json.dumps(
                result.structured_content,
                indent=2,
            ))


if __name__ == "__main__":
    asyncio.run(main())