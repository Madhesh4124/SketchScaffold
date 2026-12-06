"""Preview-only web app. It never imports or invokes the Docker execution shim."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import os
import secrets
import time
from collections import Counter
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from sketchscaffold.compose import generate_compose
from sketchscaffold.demo_budget import CombinedQuota, configured_budget
from sketchscaffold.diff import get_round_trip_diff
from sketchscaffold.images import (
    MAX_BASE64_LENGTH,
    ImageInputError,
    ImageMimeType,
    decode_image_base64,
)
from sketchscaffold.llm import GeminiProvider
from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import GraphParseError, parse_sketch_image
from sketchscaffold.quota import GeminiQuota, NvidiaQuota, RequestBudgetError
from sketchscaffold.render import render_graph_png

HERE = Path(__file__).parent
CHOICES = {
    "gemini": {
        "label": "Gemini Flash Lite",
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
    },
    "minimax": {
        "label": "MiniMax M3.1 Flash",
        "provider": "nvidia",
        "model": "minimaxai/minimax-m3.1-flash",
    },
}
EXAMPLES = ("generated_01", "generated_02", "generated_03", "generated_15")
MAX_BODY = 18 * 1024 * 1024
logger = logging.getLogger("sketchscaffold.demo")


class ImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_base64: str = Field(min_length=1, max_length=MAX_BASE64_LENGTH)
    mime_type: ImageMimeType
    model: Literal["gemini", "minimax"]


class DiffRequest(ImageRequest):
    graph: DirectedGraph


class GraphRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    graph: DirectedGraph


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BODY:
                response = JSONResponse({"detail": "Upload must be no larger than 12 MiB."}, 413)
                return await response(scope, receive, send)
            if not message.get("more_body", False):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def build_preview(graph: DirectedGraph) -> dict:
    compose = generate_compose(graph)
    return {
        "graph": graph.model_dump(mode="json"),
        "compose_yaml": compose.compose_yaml,
        "config": compose.config,
        "rendered_base64": base64.b64encode(render_graph_png(graph)).decode(),
    }


def create_app(*, budget=None, provider_factory=None, live_enabled: bool | None = None) -> FastAPI:
    app = FastAPI(title="SketchScaffold", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(BodyLimit)
    budget = budget if budget is not None else configured_budget()
    enabled = os.environ.get("DEMO_LIVE_ENABLED") == "1" if live_enabled is None else live_enabled
    salt = os.environ.get("DEMO_CLIENT_SALT") or secrets.token_hex(32)
    counts: Counter = Counter()

    def provider(choice: str):
        if provider_factory is not None:
            return provider_factory(choice)
        selected = CHOICES[choice]
        if choice == "gemini":
            return GeminiProvider(
                model=selected["model"],
                fallback_model="",
                quota=CombinedQuota(budget, GeminiQuota()),
            )
        from sketchscaffold.nvidia import NvidiaProvider

        return NvidiaProvider(
            model=selected["model"], fallback_model="", quota=CombinedQuota(budget, NvidiaQuota())
        )

    async def admit(request: Request):
        if not enabled:
            raise HTTPException(503, "Live parsing is paused. Try a saved example below.")
        address = request.client.host if request.client else "unknown"
        # Direct run.app adds one trusted hop. Never trust a caller's leftmost value.
        # Do not enable this for an additional external load balancer without revisiting it.
        if os.environ.get("K_SERVICE"):
            forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
            try:
                address = str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
        client = hashlib.sha256((salt + address).encode()).hexdigest()
        await asyncio.to_thread(budget.reserve, "client-" + client)

    async def close_provider(instance):
        client = getattr(instance, "_client", None)
        if client is not None and hasattr(client, "close"):
            await asyncio.to_thread(client.close)

    @app.middleware("http")
    async def trace(request: Request, call_next):
        started = time.monotonic()
        request_id = secrets.token_hex(8)
        response = await call_next(request)
        operation = (
            request.url.path
            if request.url.path in {"/api/parse", "/api/diff", "/api/regenerate"}
            else "other"
        )
        if operation != "other":
            counts[(operation, response.status_code)] += 1
            logger.info(
                json.dumps(
                    {
                        "request_id": request_id,
                        "operation": operation,
                        "status": response.status_code,
                        "elapsed_ms": round((time.monotonic() - started) * 1000),
                    }
                )
            )
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; "
                "style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'",
                "Cache-Control": "no-store",
                "X-Request-ID": request_id,
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return JSONResponse({"detail": "Check the image, model choice, and graph fields."}, 422)

    @app.exception_handler(ImageInputError)
    @app.exception_handler(GraphParseError)
    async def invalid_input(request, exc):
        return JSONResponse(
            {
                "detail": "The image or parsed graph could not be validated. "
                "Try a clearer sketch or a saved example."
            },
            422,
        )

    @app.exception_handler(RequestBudgetError)
    async def quota_error(request, exc):
        return JSONResponse(
            {"detail": str(exc), "examples_available": True},
            429,
            headers={"Retry-After": str(int(exc.retry_after or 86400))},
        )

    @app.exception_handler(Exception)
    async def safe_error(request, exc):
        logger.warning(json.dumps({"event": "preview_error", "error_type": type(exc).__name__}))
        return JSONResponse({"detail": "The preview could not finish. Try a saved example."}, 503)

    @app.get("/health")
    async def health():
        return {"status": "ok", "execution": "preview-only"}

    @app.get("/api/options")
    async def options():
        return {
            "live_enabled": enabled,
            "daily_attempt_limit": budget.daily,
            "models": [
                {
                    "id": key,
                    **value,
                    "available": bool(
                        os.environ.get("GEMINI_API_KEY" if key == "gemini" else "NVIDIA_API_KEY")
                    ),
                }
                for key, value in CHOICES.items()
            ],
            "examples": [
                json.loads((HERE / "demo_examples" / name / "record.json").read_text("utf-8"))[
                    "listing"
                ]
                for name in EXAMPLES
            ],
        }

    @app.get("/api/examples/{sample}")
    async def example(sample: str):
        if sample not in EXAMPLES:
            raise HTTPException(404, "Example not found")
        record = json.loads((HERE / "demo_examples" / sample / "record.json").read_text("utf-8"))
        graph = DirectedGraph.model_validate(record["graph"])
        compose = generate_compose(graph)
        record.update({"compose_yaml": compose.compose_yaml, "config": compose.config})
        return record

    @app.post("/api/parse")
    async def parse(payload: ImageRequest, request: Request):
        image = decode_image_base64(payload.image_base64, payload.mime_type)
        await admit(request)
        instance = provider(payload.model)
        try:
            graph = await parse_sketch_image(image, payload.mime_type, instance)
        finally:
            await close_provider(instance)
        result = await asyncio.to_thread(build_preview, graph)
        return {
            **result,
            "provenance": "live",
            "selection": payload.model,
            "provider": instance.last_provider,
            "model": instance.last_model,
            "diff": None,
        }

    @app.post("/api/diff")
    async def diff(payload: DiffRequest, request: Request):
        image = decode_image_base64(payload.image_base64, payload.mime_type)
        await admit(request)
        instance = provider(payload.model)
        try:
            report = await get_round_trip_diff(image, payload.graph, payload.mime_type, instance)
        finally:
            await close_provider(instance)
        return {
            "report": report.model_dump(mode="json"),
            "provider": instance.last_provider,
            "model": instance.last_model,
            "selection": payload.model,
        }

    @app.post("/api/regenerate")
    async def regenerate(payload: GraphRequest):
        return {
            **await asyncio.to_thread(build_preview, payload.graph),
            "provenance": "edited",
            "diff": None,
            "model": None,
            "provider": None,
        }

    @app.get("/metrics", response_class=PlainTextResponse)
    async def metrics():
        lines = ["# TYPE sketchscaffold_preview_requests_total counter"]
        lines.extend(
            f'sketchscaffold_preview_requests_total{{operation="{op}",status="{status}"}} {n}'
            for (op, status), n in sorted(counts.items())
        )
        return "\n".join(lines) + "\n"

    @app.get("/")
    async def index():
        return FileResponse(HERE / "static" / "index.html")

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    app.mount("/examples", StaticFiles(directory=HERE / "demo_examples"), name="examples")
    return app


def main() -> None:
    import uvicorn
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    uvicorn.run(
        create_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8080")),
        proxy_headers=False,
        access_log=False,
    )


if __name__ == "__main__":
    main()
