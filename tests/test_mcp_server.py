"""Tests for the fixed MCP tool surface and non-VLM tool calls."""

import pytest

from sketchscaffold import server


@pytest.mark.anyio
async def test_server_exposes_the_four_fixed_tools() -> None:
    tools = await server.mcp.list_tools()

    assert {tool.name for tool in tools} == {
        "parse_sketch",
        "generate_compose",
        "run_wiring_checks",
        "get_round_trip_diff",
    }


@pytest.mark.anyio
async def test_generate_compose_tool_validates_graph_input() -> None:
    graph = {
        "nodes": [{"id": "api", "label": "API", "kind": "fastapi"}],
        "edges": [],
    }

    result = await server.generate_compose(graph)

    assert "services:" in result["compose_yaml"]
    assert result["config"]["api"]["role"] == "fastapi"


@pytest.mark.anyio
async def test_generate_compose_tool_rejects_unrecognized_graph_fields() -> None:
    graph = {
        "nodes": [{"id": "api", "label": "API", "kind": "fastapi", "command": "sh"}],
        "edges": [],
    }

    with pytest.raises(ValueError):
        await server.generate_compose(graph)
