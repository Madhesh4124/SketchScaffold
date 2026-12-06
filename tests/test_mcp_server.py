"""Tests for the fixed MCP tool surface and non-VLM tool calls."""

from types import SimpleNamespace

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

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
    assert all("ctx" not in tool.inputSchema.get("properties", {}) for tool in tools)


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


@pytest.mark.anyio
async def test_client_receives_advertised_logging_and_tool_lifecycle():
    messages = []

    async def collect(message):
        messages.append(message)

    options = server.mcp._mcp_server.create_initialization_options()
    assert options.capabilities.logging is not None
    async with create_connected_server_and_client_session(
        server.mcp, logging_callback=collect
    ) as client:
        await client.set_logging_level("info")
        result = await client.call_tool(
            "generate_compose",
            {"graph": {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}},
        )
        assert not result.isError
    assert [message.data for message in messages] == [
        {"tool": "generate_compose", "event": "started"},
        {"tool": "generate_compose", "event": "completed", "services": 1},
    ]
    assert all(message.logger == "sketchscaffold" for message in messages)


@pytest.mark.anyio
async def test_error_threshold_logs_failure_without_user_input_or_error_text():
    messages = []

    async def collect(message):
        messages.append(message)

    async with create_connected_server_and_client_session(
        server.mcp, logging_callback=collect
    ) as client:
        await client.set_logging_level("error")
        result = await client.call_tool(
            "parse_sketch", {"image_base64": "sensitive-key-not-an-image!"}
        )
        assert result.isError
    assert len(messages) == 1
    assert messages[0].level == "error"
    assert messages[0].data == {
        "tool": "parse_sketch",
        "event": "failed",
        "error_type": "ImageInputError",
    }
    assert "sensitive-key" not in messages[0].model_dump_json()


@pytest.mark.anyio
async def test_logging_levels_are_independent_between_connected_clients():
    first, second = [], []

    async def collect_first(message):
        first.append(message)

    async def collect_second(message):
        second.append(message)

    async with create_connected_server_and_client_session(
        server.mcp, logging_callback=collect_first
    ) as client_one:
        async with create_connected_server_and_client_session(
            server.mcp, logging_callback=collect_second
        ) as client_two:
            await client_one.set_logging_level("emergency")
            await client_two.set_logging_level("debug")
            args = {
                "graph": {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}
            }
            assert not (await client_one.call_tool("generate_compose", args)).isError
            assert not (await client_two.call_tool("generate_compose", args)).isError
    assert first == []
    assert len(second) == 2


@pytest.mark.anyio
async def test_wiring_failure_report_emits_warning_without_container_logs(monkeypatch):
    messages = []

    async def collect(message):
        messages.append(message)

    report = SimpleNamespace(
        status="Compose wiring failed",
        edges=[],
        model_dump=lambda **kwargs: {"status": "Compose wiring failed", "logs": "private logs"},
    )
    monkeypatch.setattr(server, "check_wiring", lambda *args: report)
    async with create_connected_server_and_client_session(
        server.mcp, logging_callback=collect
    ) as client:
        await client.set_logging_level("warning")
        result = await client.call_tool(
            "run_wiring_checks",
            {"graph": {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}},
        )
        assert not result.isError  # Tool returns a report; the wiring itself failed.
    assert len(messages) == 1
    assert messages[0].level == "warning"
    assert messages[0].data["status"] == "Compose wiring failed"
    assert "private logs" not in messages[0].model_dump_json()


@pytest.mark.anyio
async def test_mcp_diff_returns_versioned_claims_and_local_suppression_audit(monkeypatch):
    import base64
    import json
    from io import BytesIO

    from PIL import Image

    from sketchscaffold.diff import get_round_trip_diff

    class Provider:
        async def generate_json(self, *args):
            return json.dumps(
                {
                    "schema_version": "structured-v1",
                    "missed_nodes": [],
                    "extra_nodes": [],
                    "misread_arrows": [
                        {
                            "source_id": "api",
                            "target_id": "worker",
                            "source_label": "API",
                            "target_label": "Worker",
                            "edge_type": "http-call",
                            "issue": "missing",
                            "observed_type": None,
                            "evidence": "Model visual claim",
                        }
                    ],
                    "uncertain_observations": [],
                    "summary": "An arrow is missing",
                }
            )

    async def compare(image, graph, mime):
        return await get_round_trip_diff(image, graph, mime, Provider())

    monkeypatch.setattr(server, "make_round_trip_diff", compare)
    output = BytesIO()
    Image.new("RGB", (20, 20), "white").save(output, format="PNG")
    async with create_connected_server_and_client_session(server.mcp) as client:
        result = await client.call_tool(
            "get_round_trip_diff",
            {
                "original_image_base64": base64.b64encode(output.getvalue()).decode(),
                "graph": {
                    "nodes": [
                        {"id": "api", "label": "API", "kind": "fastapi"},
                        {"id": "worker", "label": "Worker", "kind": "fastapi"},
                    ],
                    "edges": [{"source": "api", "target": "worker", "type": "http-call"}],
                },
            },
        )
    assert not result.isError
    report = result.structuredContent
    assert report["schema_version"] == "structured-v1"
    assert report["misread_arrows"] == []
    assert report["discarded_claims"][0]["reason"] == "already_present"
    assert report["model_summary"] == "An arrow is missing"
