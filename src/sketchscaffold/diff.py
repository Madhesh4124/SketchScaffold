"""Single-pass comparison between an input sketch and the rendered graph."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, ValidationError

from sketchscaffold.images import ImageMimeType, validate_image_bytes
from sketchscaffold.llm import GeminiProvider
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import render_graph_png

DIFF_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "missed_nodes": {"type": "array", "items": {"type": "string"}},
        "extra_nodes": {"type": "array", "items": {"type": "string"}},
        "misread_arrows": {"type": "array", "items": {"type": "string"}},
        "uncertain_observations": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": [
        "missed_nodes",
        "extra_nodes",
        "misread_arrows",
        "uncertain_observations",
        "summary",
    ],
    "additionalProperties": False,
}


class DiffReport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    missed_nodes: list[str]
    extra_nodes: list[str]
    misread_arrows: list[str]
    uncertain_observations: list[str]
    summary: str


class RoundTripDiffError(ValueError):
    """Raised when the model cannot return a valid visual comparison."""


async def get_round_trip_diff(
    original_image: bytes,
    graph: DirectedGraph,
    mime_type: ImageMimeType | None = None,
    provider: GeminiProvider | None = None,
) -> DiffReport:
    original_mime = validate_image_bytes(original_image, mime_type)
    rendered_graph = render_graph_png(graph)
    gemini = provider or GeminiProvider()
    prompt = """Compare two images of the same intended architecture.
The first is the user's original sketch; the second is the parsed graph rendering.
List original-only nodes as missed_nodes and rendering-only nodes as extra_nodes.
In misread_arrows, describe missing connections, reversed directions, or incorrect edge labels.
Put ambiguous visual evidence in uncertain_observations instead of asserting it.
Do not claim the wiring check validates the original architecture.
Return only the requested structured result."""

    for attempt in range(2):
        output = await gemini.generate_json(
            prompt,
            [(original_image, original_mime), (rendered_graph, "image/png")],
            DIFF_RESPONSE_SCHEMA,
        )
        try:
            payload = json.loads(output)
            return DiffReport.model_validate(payload)
        except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
            if attempt == 0:
                prompt += (
                    "\nThe previous result failed local validation. Compare the two images again "
                    "and correct the structured result."
                )
                continue
            raise RoundTripDiffError(
                "Gemini did not return a valid diff after one correction attempt"
            ) from None

    raise RoundTripDiffError("Gemini did not return a valid diff")
