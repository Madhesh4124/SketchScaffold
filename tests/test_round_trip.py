"""Tests for graph rendering and structured visual-diff handling."""

import json
from io import BytesIO

import pytest
from PIL import Image

from sketchscaffold.diff import DiffReport, RoundTripDiffError, get_round_trip_diff
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import render_graph_png


def _graph() -> DirectedGraph:
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "API", "kind": "fastapi"},
                {"id": "cache", "label": "Cache", "kind": "redis"},
            ],
            "edges": [{"source": "api", "target": "cache", "type": "db-connection"}],
        }
    )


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


def test_renderer_produces_png_dimensions_for_the_graph() -> None:
    rendered = render_graph_png(_graph())
    with Image.open(BytesIO(rendered)) as image:
        assert image.format == "PNG"
        assert image.width >= 300
        assert image.height >= 100


@pytest.mark.anyio
async def test_diff_returns_schema_valid_report_and_compares_two_images() -> None:
    provider = FakeProvider(
        json.dumps(
            {
                "schema_version": "structured-v1",
                "missed_nodes": [
                    {
                        "node_id": None,
                        "label": "Database",
                        "kind": "postgres",
                        "evidence": "Original has a database node",
                    }
                ],
                "extra_nodes": [],
                "misread_arrows": [],
                "uncertain_observations": [],
                "summary": "One component and one arrow may be missing.",
            }
        )
    )

    report = await get_round_trip_diff(_png_bytes(), _graph(), "image/png", provider)

    assert isinstance(report, DiffReport)
    assert report.missed_nodes[0].label == "Database"
    assert len(provider.calls[0][1]) == 2
    assert provider.calls[0][1][1][1] == "image/png"
    assert _graph().model_dump_json() in provider.calls[0][0]
    assert "canonical" in provider.calls[0][0].lower()


@pytest.mark.anyio
async def test_diff_retries_invalid_output_once() -> None:
    provider = FakeProvider(
        '{"missed_nodes":[]}',
        json.dumps(
            {
                "schema_version": "structured-v1",
                "missed_nodes": [],
                "extra_nodes": [],
                "misread_arrows": [],
                "uncertain_observations": [],
                "summary": "No clear differences.",
            }
        ),
    )

    report = await get_round_trip_diff(_png_bytes(), _graph(), "image/png", provider)

    assert report.model_summary == "No clear differences."
    assert len(provider.calls) == 2


@pytest.mark.anyio
async def test_diff_raises_a_safe_error_after_two_invalid_results() -> None:
    provider = FakeProvider("no", "still no")

    with pytest.raises(RoundTripDiffError, match="one correction attempt"):
        await get_round_trip_diff(_png_bytes(), _graph(), "image/png", provider)
