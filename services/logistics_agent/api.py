import os
import uuid

from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from langchain_core.messages import HumanMessage
from langgraph.types import Command
from mcp import Client

from .graph import build_graph
from .checkpoint import get_checkpointer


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
            return {
                "thread_id": thread_id,
                "status": "pending_approval",
                "review": interrupts[0].value,
            }

        return {
            "thread_id": thread_id,
            "status": "completed",
            "answer": result["messages"][-1].content,
        }


@app.post("/review")
async def review(request: ReviewRequest):

    config = get_config(request.thread_id)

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

        result = await graph.ainvoke(
            Command(
                resume={
                    "decision": request.decision,
                    "reviewer": request.reviewer,
                }
            ),
            config=config,
        )

        return {
            "thread_id": request.thread_id,
            "status": "completed",
            "review_results": result["review_results"],
        }
