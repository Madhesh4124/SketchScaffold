"""The single stdio MCP server for the fixed SketchScaffold pipeline."""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from weakref import WeakKeyDictionary

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import LoggingLevel

from sketchscaffold.compose import generate_compose as build_compose
from sketchscaffold.diff import get_round_trip_diff as make_round_trip_diff
from sketchscaffold.images import decode_image_base64
from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import parse_sketch_image
from sketchscaffold.wiring import run_wiring_checks as check_wiring

mcp = FastMCP("SketchScaffold")
_levels: WeakKeyDictionary = WeakKeyDictionary()
_severity = {
    level: index
    for index, level in enumerate(
        ["debug", "info", "notice", "warning", "error", "critical", "alert", "emergency"]
    )
}


@mcp._mcp_server.set_logging_level()
async def set_logging_level(level: LoggingLevel) -> None:
    """Advertise MCP logging and keep each client's threshold independent."""
    session = mcp._mcp_server.request_context.session
    _levels[session] = level


async def _emit(ctx: Context | None, level: LoggingLevel, data: dict[str, Any]) -> None:
    if ctx is None:
        return
    if _severity[level] < _severity[_levels.get(ctx.session, "info")]:
        return
    await ctx.session.send_log_message(
        level=level,
        logger="sketchscaffold",
        data=data,
        related_request_id=ctx.request_id,
    )


@asynccontextmanager
async def _tool_logs(ctx: Context | None, tool: str) -> AsyncIterator[dict[str, Any]]:
    """Emit only explicitly allowlisted metadata, never raw input or error text."""
    await _emit(ctx, "info", {"tool": tool, "event": "started"})
    details: dict[str, Any] = {}
    try:
        yield details
    except Exception as exc:
        await _emit(
            ctx, "error", {"tool": tool, "event": "failed", "error_type": type(exc).__name__}
        )
        raise
    else:
        level = "warning" if details.get("status") == "Compose wiring failed" else "info"
        await _emit(ctx, level, {"tool": tool, "event": "completed", **details})


def _validate_graph(graph: dict[str, Any]) -> DirectedGraph:
    return DirectedGraph.model_validate(graph)


@mcp.tool()
async def parse_sketch(
    image_base64: str,
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png",
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Parse a PNG, JPEG, or WebP architecture sketch into the validated service graph."""
    async with _tool_logs(ctx, "parse_sketch") as details:
        image_bytes = decode_image_base64(image_base64, mime_type)
        graph = await parse_sketch_image(image_bytes, mime_type)
        details.update(nodes=len(graph.nodes), edges=len(graph.edges))
        return graph.model_dump(mode="json")


@mcp.tool()
async def generate_compose(graph: dict[str, Any], ctx: Context | None = None) -> dict[str, Any]:
    """Generate a Pydantic-validated Compose preview and per-service config."""
    async with _tool_logs(ctx, "generate_compose") as details:
        parsed_graph = _validate_graph(graph)
        artifacts = build_compose(parsed_graph)
        details.update(services=len(parsed_graph.nodes))
        return {"compose_yaml": artifacts.compose_yaml, "config": artifacts.config}


@mcp.tool()
async def run_wiring_checks(graph: dict[str, Any], ctx: Context | None = None) -> dict[str, Any]:
    """Run only the restricted local wiring checks for this graph, then tear down the stack."""
    async with _tool_logs(ctx, "run_wiring_checks") as details:
        parsed_graph = _validate_graph(graph)
        with tempfile.TemporaryDirectory(prefix="sketchscaffold-mcp-") as temp:
            compose_dir = Path(temp)
            build_compose(parsed_graph, compose_dir)
            report = await asyncio.to_thread(check_wiring, parsed_graph, compose_dir)
        details.update(status=report.status, edges=len(report.edges))
        return report.model_dump(mode="json")


@mcp.tool()
async def get_round_trip_diff(
    original_image_base64: str,
    graph: dict[str, Any],
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png",
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Compare the original sketch with a rendering of the parsed graph."""
    async with _tool_logs(ctx, "get_round_trip_diff"):
        image_bytes = decode_image_base64(original_image_base64, mime_type)
        parsed_graph = _validate_graph(graph)
        report = await make_round_trip_diff(image_bytes, parsed_graph, mime_type)
        return report.model_dump(mode="json")


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
