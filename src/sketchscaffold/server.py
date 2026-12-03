"""The single stdio MCP server for the fixed SketchScaffold pipeline."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from sketchscaffold.compose import generate_compose as build_compose
from sketchscaffold.diff import get_round_trip_diff as make_round_trip_diff
from sketchscaffold.images import decode_image_base64
from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import parse_sketch_image
from sketchscaffold.wiring import run_wiring_checks as check_wiring

mcp = FastMCP("SketchScaffold")


def _validate_graph(graph: dict[str, Any]) -> DirectedGraph:
    return DirectedGraph.model_validate(graph)


@mcp.tool()
async def parse_sketch(
    image_base64: str,
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png",
) -> dict[str, Any]:
    """Parse a PNG, JPEG, or WebP architecture sketch into the validated service graph."""
    image_bytes = decode_image_base64(image_base64, mime_type)
    graph = await parse_sketch_image(image_bytes, mime_type)
    return graph.model_dump(mode="json")


@mcp.tool()
async def generate_compose(graph: dict[str, Any]) -> dict[str, Any]:
    """Generate a Pydantic-validated Compose preview and per-service config."""
    parsed_graph = _validate_graph(graph)
    artifacts = build_compose(parsed_graph)
    return {"compose_yaml": artifacts.compose_yaml, "config": artifacts.config}


@mcp.tool()
async def run_wiring_checks(graph: dict[str, Any]) -> dict[str, Any]:
    """Run only the restricted local wiring checks for this graph, then tear down the stack."""
    parsed_graph = _validate_graph(graph)
    with tempfile.TemporaryDirectory(prefix="sketchscaffold-mcp-") as temp:
        compose_dir = Path(temp)
        build_compose(parsed_graph, compose_dir)
        report = await asyncio.to_thread(check_wiring, parsed_graph, compose_dir)
    return report.model_dump(mode="json")


@mcp.tool()
async def get_round_trip_diff(
    original_image_base64: str,
    graph: dict[str, Any],
    mime_type: Literal["image/png", "image/jpeg", "image/webp"] = "image/png",
) -> dict[str, Any]:
    """Compare the original sketch with a rendering of the parsed graph."""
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
