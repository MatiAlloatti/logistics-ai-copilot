import os
import uuid
from time import perf_counter
from pathlib import Path
from pydantic import BaseModel

from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.routing import APIRoute

from langchain_core.messages import HumanMessage
from langgraph.types import Command
from mcp import Client

from .graph import build_graph
from .checkpoint import get_checkpointer
from services.logistics_agent.telemetry import log_event

from .operations import get_operations
from .observability import get_observability
from .evaluation_report import get_evaluation_report


app = FastAPI(title="Logistics AI Copilot")


class ChatRequest(BaseModel):
    question: str


class ReviewRequest(BaseModel):
    thread_id: str
    decision: Literal["approved", "rejected"]
    reviewer: str


def get_config(thread_id: str):
    return {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 20,
    }


@asynccontextmanager
async def graph_session():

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

            yield graph


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/chat")
async def chat(request: ChatRequest):

    thread_id = str(uuid.uuid4())
    config = get_config(thread_id)
    start = perf_counter()

    log_event(
        "workflow_started",
        thread_id=thread_id,
    )

    try:
        async with graph_session() as graph:

            result = await graph.ainvoke(
                {
                    "messages": [
                        HumanMessage(
                            content=request.question
                        )
                    ]
                },
                config=config,
            )

            interrupts = result.get("__interrupt__", [])

            if interrupts:
                review_data = interrupts[0].value

                log_event(
                    "human_review_requested",
                    thread_id=thread_id,
                    proposals_count=len(
                        review_data.get("proposals", [])
                    ),
                    latency_ms=round(
                        (perf_counter() - start) * 1000, 2
                    ),
                )

                return {
                    "thread_id": thread_id,
                    "status": "pending_approval",
                    "review": review_data,
                }

            log_event(
                "workflow_completed",
                thread_id=thread_id,
                phase="initial",
                latency_ms=round(
                    (perf_counter() - start) * 1000, 2
                ),
            )

            return {
                "thread_id": thread_id,
                "status": "completed",
                "answer": result["messages"][-1].content,
            }

    except Exception as exc:
        log_event(
            "workflow_failed",
            thread_id=thread_id,
            phase="initial",
            error_type=type(exc).__name__,
            latency_ms=round(
                (perf_counter() - start) * 1000, 2
            ),
        )
        raise


@app.post("/review")
async def review(request: ReviewRequest):

    thread_id = request.thread_id
    config = get_config(thread_id)
    start = perf_counter()

    try:
        async with graph_session() as graph:

            state = await graph.aget_state(config)

            if not state.values:
                return JSONResponse(
                    status_code=404,
                    content={"detail": "Workflow not found"},
                )

            if "human_review" not in state.next:
                return JSONResponse(
                    status_code=409,
                    content={"detail": "No pending human review"},
                )

            log_event(
                "workflow_resumed",
                thread_id=thread_id,
                decision=request.decision,
            )

            result = await graph.ainvoke(
                Command(
                    resume={
                        "decision": request.decision,
                        "reviewer": request.reviewer,
                    }
                ),
                config=config,
            )

            review_results = result["review_results"]

            log_event(
                "workflow_completed",
                thread_id=thread_id,
                phase="review",
                decision=request.decision,
                proposals_count=len(review_results),
                latency_ms=round(
                    (perf_counter() - start) * 1000, 2
                ),
            )

            return {
                "thread_id": thread_id,
                "status": "completed",
                "review_results": review_results,
            }

    except Exception as exc:
        log_event(
            "workflow_failed",
            thread_id=thread_id,
            phase="review",
            error_type=type(exc).__name__,
            latency_ms=round(
                (perf_counter() - start) * 1000, 2
            ),
        )
        raise


@app.get("/operations")
def operations():
    return get_operations()


@app.get("/observability")
def observability():
    return get_observability()


@app.get("/evaluations")
def evaluations():
    return get_evaluation_report()


# Production frontend integration

api_paths = {
    "/health",
    "/chat",
    "/review",
    "/operations",
    "/observability",
    "/evaluations",
}

for route in list(app.routes):

    if (
        isinstance(route, APIRoute)
        and route.path in api_paths
    ):
        app.add_api_route(
            path=f"/api{route.path}",
            endpoint=route.endpoint,
            methods=list(route.methods or []),
            include_in_schema=False,
        )


frontend_dir = Path(
    os.getenv(
        "FRONTEND_DIR",
        str(
            Path(__file__).resolve().parents[2]
            / "frontend"
            / "dist"
        ),
    )
)

if (frontend_dir / "index.html").is_file():

    app.mount(
        "/",
        StaticFiles(
            directory=str(frontend_dir),
            html=True,
        ),
        name="frontend",
    )
