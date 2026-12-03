"""Tests for model output validation and the bounded correction attempt."""

from io import BytesIO

import pytest
from PIL import Image

from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import GraphParseError, parse_sketch_image


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (20, 12), "white").save(output, format="PNG")
    return output.getvalue()


class FakeProvider:
    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls = []

    async def generate_json(self, prompt, images, schema):
        self.calls.append((prompt, images, schema))
        return self.responses.pop(0)


def _valid_graph_json() -> str:
    return '{"nodes":[{"id":"api","label":"API","kind":"fastapi"}],"edges":[]}'


@pytest.mark.anyio
async def test_parser_returns_only_pydantic_validated_graph() -> None:
    provider = FakeProvider(_valid_graph_json())

    graph = await parse_sketch_image(_png_bytes(), "image/png", provider=provider)

    assert isinstance(graph, DirectedGraph)
    assert len(provider.calls) == 1
    assert provider.calls[0][1][0][1] == "image/png"


@pytest.mark.anyio
async def test_parser_retries_once_after_invalid_model_output() -> None:
    provider = FakeProvider(
        '{"nodes":[{"id":"api","label":"API","kind":"fastapi","command":"sh"}],"edges":[]}',
        _valid_graph_json(),
    )

    graph = await parse_sketch_image(_png_bytes(), "image/png", provider=provider)

    assert graph.nodes[0].id == "api"
    assert len(provider.calls) == 2
    assert "failed local schema validation" in provider.calls[1][0]


@pytest.mark.anyio
async def test_parser_fails_safely_after_second_invalid_response() -> None:
    provider = FakeProvider("not json", "still not json")

    with pytest.raises(GraphParseError, match="one correction attempt"):
        await parse_sketch_image(_png_bytes(), "image/png", provider=provider)
