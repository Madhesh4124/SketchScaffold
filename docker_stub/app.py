"""Container entry point for the prebuilt local FastAPI wiring stub."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import psycopg
import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("sketchscaffold.stub")
ROLE = os.environ.get("ROLE", "")
EDGES = json.loads(os.environ.get("EDGES_JSON", "[]"))


async def _check_edge(edge: dict) -> None:
    target = edge["target"]
    target_kind = edge["target_kind"]
    edge_type = edge["type"]
    if edge_type == "http-call":
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            response = await client.get(f"http://{target}:8000/health")
            response.raise_for_status()
        return

    port = {"fastapi": 8000, "redis": 6379, "postgres": 5432}[target_kind]
    if edge_type == "tcp-dep":
        reader, writer = await asyncio.wait_for(asyncio.open_connection(target, port), timeout=2)
        writer.close()
        await writer.wait_closed()
        del reader
        return

    if edge_type != "db-connection":
        raise ValueError(f"unsupported edge type: {edge_type}")
    password = edge["password"]
    if target_kind == "redis":
        client = redis.Redis(host=target, port=port, password=password, socket_connect_timeout=2)
        try:
            await client.ping()
        finally:
            await client.aclose()
        return
    async with await psycopg.AsyncConnection.connect(
        host=target,
        port=port,
        dbname="sketchscaffold",
        user="sketchscaffold",
        password=password,
        connect_timeout=2,
    ) as connection:
        async with connection.cursor() as cursor:
            await cursor.execute("SELECT 1")
            if (await cursor.fetchone()) != (1,):
                raise ConnectionError("Postgres did not return SELECT 1")


async def _check_with_retry(source: str, edge: dict) -> None:
    deadline = asyncio.get_running_loop().time() + 25
    error = "connection did not become ready"
    while asyncio.get_running_loop().time() < deadline:
        try:
            await _check_edge(edge)
            logger.info(
                "SKETCHSCAFFOLD_WIRE_RESULT %s",
                json.dumps(
                    {
                        "source": source,
                        "target": edge["target"],
                        "type": edge["type"],
                        "ok": True,
                    },
                    sort_keys=True,
                ),
            )
            return
        except Exception as exc:  # Retry transient startup ordering and report the final failure.
            error = f"{type(exc).__name__}: {exc}"
            await asyncio.sleep(1)
    logger.error(
        "SKETCHSCAFFOLD_WIRE_RESULT %s",
        json.dumps(
            {
                "source": source,
                "target": edge["target"],
                "type": edge["type"],
                "ok": False,
                "error": error,
            },
            sort_keys=True,
        ),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.edge_checks = [
        asyncio.create_task(_check_with_retry(edge["source"], edge)) for edge in EDGES
    ]
    yield
    for task in app.state.edge_checks:
        if not task.done():
            task.cancel()
    await asyncio.gather(*app.state.edge_checks, return_exceptions=True)


app = FastAPI(title="SketchScaffold wiring stub", lifespan=lifespan)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "role": ROLE})
