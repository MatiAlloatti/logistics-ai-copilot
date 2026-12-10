from mcp.server import MCPServer

mcp = MCPServer("Logistics MCP")

SHIPMENTS = [
    {
        "id": "S001",
        "origin": "Chicago",
        "destination": "Detroit",
        "weight_kg": 1200,
        "cost_usd": 850,
    },
    {
        "id": "S002",
        "origin": "Chicago",
        "destination": "Detroit",
        "weight_kg": 800,
        "cost_usd": 650,
    },
    {
        "id": "S003",
        "origin": "Chicago",
        "destination": "Boston",
        "weight_kg": 2100,
        "cost_usd": 1200,
    },
]


@mcp.tool()
def get_shipments() -> list[dict]:
    """Retrieve all scheduled shipments."""
    return SHIPMENTS


@mcp.tool()
def get_shipment_details(shipment_id: str) -> dict:
    """Retrieve a shipment by its unique ID."""
    for shipment in SHIPMENTS:
        if shipment["id"] == shipment_id:
            return shipment

    raise ValueError(f"Shipment {shipment_id} not found")


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000,
    )
