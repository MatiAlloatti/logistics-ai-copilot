import json

from mcp import Client


async def discover_tools(client: Client) -> list[dict]:
    result = await client.list_tools()

    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            },
        }
        for tool in result.tools
    ]


async def execute_tool(
    client: Client,
    name: str,
    arguments: dict,
) -> str:

    result = await client.call_tool(
        name,
        arguments=arguments,
    )

    if result.is_error:
        return json.dumps({
            "error": str(result.content)
        })

    if result.structured_content is not None:
        return json.dumps(
            result.structured_content,
            default=str,
        )

    return json.dumps([
        item.model_dump(mode="json")
        for item in result.content
    ])
