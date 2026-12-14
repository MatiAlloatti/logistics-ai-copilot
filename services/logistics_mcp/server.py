import os
import json
import uuid
from collections import defaultdict

from azure.identity import DefaultAzureCredential
from azure.data.tables import TableServiceClient, UpdateMode
from mcp.server import MCPServer

from datetime import datetime, timezone
from azure.core import MatchConditions


mcp = MCPServer("Logistics MCP")

service = TableServiceClient(
    endpoint=os.environ["AZURE_TABLE_ENDPOINT"],
    credential=DefaultAzureCredential(),
)

shipments_table = service.get_table_client("Shipments")
proposals_table = service.get_table_client("Proposals")


def serialize_shipment(entity):
    return {
        "id": entity["RowKey"],
        "origin": entity["PartitionKey"],
        "destination": entity["destination"],
        "weight_kg": entity["weight_kg"],
        "cost_usd": entity["cost_usd"],
        "cargo_type": entity["cargo_type"],
        "priority": entity["priority"],
        "status": entity["status"],
    }


@mcp.tool()
def get_shipments() -> list[dict]:
    """Retrieve all scheduled shipments."""
    entities = shipments_table.query_entities(
        query_filter="status eq 'scheduled'"
    )

    return [
        serialize_shipment(e) for e in entities
    ]


@mcp.tool()
def get_shipment_details(
    origin: str,
    shipment_id: str,
) -> dict:
    """Retrieve a shipment by origin and shipment ID."""
    entity = shipments_table.get_entity(
        partition_key=origin,
        row_key=shipment_id,
    )

    return serialize_shipment(entity)


@mcp.tool()
def propose_consolidation() -> list[dict]:
    """
    Generate tentative shipment consolidation proposals.
    Proposals require human approval before execution.
    """

    groups = defaultdict(list)

    for shipment in get_shipments():
        if shipment["cargo_type"] != "regular":
            continue

        if shipment["priority"] != "standard":
            continue

        key = (
            shipment["origin"],
            shipment["destination"],
        )
        groups[key].append(shipment)

    proposals = []

    for (origin, destination), group in groups.items():

        if len(group) < 2:
            continue

        weight = sum(s["weight_kg"] for s in group)
        original_cost = sum(s["cost_usd"] for s in group)

        if weight > 10_000:
            continue

        # Synthetic cost model for the demo
        proposed_cost = round(original_cost * 0.75, 2)
        savings = original_cost - proposed_cost

        proposal = {
            "proposal_id": str(uuid.uuid4()),
            "origin": origin,
            "destination": destination,
            "shipment_ids": [s["id"] for s in group],
            "total_weight_kg": weight,
            "original_cost_usd": original_cost,
            "proposed_cost_usd": proposed_cost,
            "estimated_savings_usd": savings,
            "status": "pending_approval",
        }

        proposals_table.create_entity({
            "PartitionKey": origin,
            "RowKey": proposal["proposal_id"],
            "destination": destination,
            "status": "pending_approval",
            "payload": json.dumps(proposal),
        })

        proposals.append(proposal)

    return proposals


@mcp.tool()
def record_proposal_decision(
    origin: str,
    proposal_id: str,
    decision: str,
    reviewer: str,
) -> dict:
    """Record a human decision on a pending proposal."""

    if decision not in {"approved", "rejected"}:
        raise ValueError("Invalid decision")

    entity = proposals_table.get_entity(
        partition_key=origin,
        row_key=proposal_id,
    )

    if entity["status"] != "pending_approval":
        raise ValueError("Proposal is no longer pending")

    proposal = json.loads(entity["payload"])

    proposal["status"] = decision
    proposal["reviewed_by"] = reviewer
    proposal["reviewed_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    entity["status"] = decision
    entity["payload"] = json.dumps(proposal)

    proposals_table.update_entity(
        entity=entity,
        mode=UpdateMode.MERGE,
        etag=entity.metadata["etag"],
        match_condition=MatchConditions.IfNotModified,
    )

    return proposal


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host=os.getenv("MCP_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_PORT", "8000")),
    )
