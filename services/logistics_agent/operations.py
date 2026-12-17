import os
import json

from collections import Counter

from azure.identity import DefaultAzureCredential
from azure.data.tables import TableClient


def get_operations():

    with DefaultAzureCredential() as credential:

        def read_table(table_name):

            with TableClient(
                endpoint=os.environ["AZURE_TABLE_ENDPOINT"],
                table_name=table_name,
                credential=credential,
            ) as table:

                records = []

                for entity in table.list_entities():

                    payload = entity.get("payload")

                    record = (
                        json.loads(payload)
                        if isinstance(payload, str)
                        else dict(entity)
                    )

                    if "status" in entity:
                        record["status"] = entity["status"]

                    records.append(record)

                return records

        shipments = read_table("Shipments")
        proposals = read_table("Proposals")

    scheduled = [
        shipment
        for shipment in shipments
        if shipment.get("status") == "scheduled"
    ]

    proposal_counts = Counter(
        proposal.get("status", "unknown")
        for proposal in proposals
    )

    routes = Counter(
        (
            shipment.get("origin", shipment.get("PartitionKey")),
            shipment.get("destination"),
        )
        for shipment in scheduled
    )

    return {
        "metrics": {
            "total_shipments": len(shipments),
            "scheduled_shipments": len(scheduled),
            "active_routes": len(routes),
            "total_proposals": len(proposals),
            "pending_proposals": proposal_counts["pending_approval"],
            "approved_proposals": proposal_counts["approved"],
            "rejected_proposals": proposal_counts["rejected"],
        },
        "shipments": shipments,
        "proposals": proposals,
    }
