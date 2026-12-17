
import os

from datetime import timedelta

from azure.identity import DefaultAzureCredential
from azure.monitor.query import (
    LogsQueryClient,
    LogsQueryStatus,
)


QUERY = """
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == 'app-logistics-agent'
| extend data = parse_json(Log)
| where isnotempty(data.event)
| extend
    Event = tostring(data.event),
    Latency = todouble(data.latency_ms),
    Tokens = tolong(data.total_tokens),
    InputTokens = tolong(data.input_tokens),
    OutputTokens = tolong(data.output_tokens)
| summarize
    count = count(),
    avg_latency_ms = avg(Latency),
    p95_latency_ms = percentile(Latency, 95),
    total_tokens = sum(Tokens),
    input_tokens = sum(InputTokens),
    output_tokens = sum(OutputTokens)
    by Event
| order by Event asc
"""


def get_observability():

    with DefaultAzureCredential() as credential:

        with LogsQueryClient(credential) as client:

            response = client.query_workspace(
                workspace_id=os.environ["LAW_CUSTOMER_ID"],
                query=QUERY,
                timespan=timedelta(hours=24),
            )

            if response.status != LogsQueryStatus.SUCCESS:
                raise RuntimeError(
                    "Log Analytics query returned partial results"
                )

            events = []

            for table in response.tables:

                for row in table.rows:

                    events.append(
                        dict(zip(table.columns, row))
                    )

    by_event = {
        event["Event"]: event
        for event in events
    }

    started = by_event.get(
        "workflow_started", {}
    )

    completed = by_event.get(
        "workflow_completed", {}
    )

    failed = by_event.get(
        "workflow_failed", {}
    )

    llm = by_event.get(
        "llm_completed", {}
    )

    tools = by_event.get(
        "tool_completed", {}
    )

    return {
        "source": "Azure Log Analytics",
        "window_hours": 24,
        "metrics": {
            "workflows_started": started.get("count", 0),
            "workflows_completed": completed.get("count", 0),
            "workflows_failed": failed.get("count", 0),
            "llm_calls": llm.get("count", 0),
            "tool_calls": tools.get("count", 0),
            "total_tokens": llm.get("total_tokens", 0),
            "input_tokens": llm.get("input_tokens", 0),
            "output_tokens": llm.get("output_tokens", 0),
            "avg_workflow_latency_ms": completed.get(
                "avg_latency_ms"
            ),
        },
        "events": events,
    }

