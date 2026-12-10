import os

from azure.identity import DefaultAzureCredential
from azure.data.tables import TableServiceClient

service = TableServiceClient(
    endpoint=os.environ["AZURE_TABLE_ENDPOINT"],
    credential=DefaultAzureCredential(),
)

shipments = service.create_table_if_not_exists("Shipments")
service.create_table_if_not_exists("Proposals")

data = [
    ("S001", "Chicago", "Detroit", 1200, 850),
    ("S002", "Chicago", "Detroit", 800, 650),
    ("S003", "Chicago", "Boston", 2100, 1200),
    ("S004", "Chicago", "Detroit", 3200, 1100),
    ("S005", "Chicago", "Boston", 1800, 950),
    ("S006", "New York", "Boston", 2400, 800),
    ("S007", "New York", "Boston", 1600, 700),
    ("S008", "New York", "Boston", 4200, 1300),
]

for shipment_id, origin, destination, weight, cost in data:
    shipments.upsert_entity({
        "PartitionKey": origin,
        "RowKey": shipment_id,
        "destination": destination,
        "weight_kg": weight,
        "cost_usd": cost,
        "cargo_type": "regular",
        "priority": "standard",
        "status": "scheduled",
    })

    print(f"UPSERTED: {shipment_id}")

print("DONE")
