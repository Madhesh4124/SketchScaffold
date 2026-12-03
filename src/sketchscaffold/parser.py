"""Parse sketch images into the validated allowlisted graph."""

from __future__ import annotations

from pydantic import ValidationError

from sketchscaffold.images import ImageMimeType, validate_image_bytes
from sketchscaffold.llm import GeminiProvider
from sketchscaffold.models import DirectedGraph

GRAPH_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "nodes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "kind": {"type": "string", "enum": ["fastapi", "redis", "postgres"]},
                },
                "required": ["id", "label", "kind"],
                "additionalProperties": False,
            },
        },
        "edges": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "target": {"type": "string"},
                    "type": {
                        "type": "string",
                        "enum": ["http-call", "tcp-dep", "db-connection"],
                    },
                },
                "required": ["source", "target", "type"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["nodes", "edges"],
    "additionalProperties": False,
}

PARSE_PROMPT = """Read the architecture sketch image and extract its service graph.
Only create clearly drawn services. Supported kinds are fastapi, redis, and postgres.
Use concise lowercase ids based on visible labels, and preserve each visible service label.
Create an edge only when an arrow clearly connects two recognized services; follow its arrowhead.
Use only http-call, tcp-dep, or db-connection. http-call joins FastAPI to FastAPI.
db-connection goes from FastAPI to Redis or Postgres. tcp-dep starts at FastAPI.
Do not invent nodes or edges. If an arrow or service kind is unclear, omit it.
Return only the requested structured result."""


class GraphParseError(ValueError):
    """Raised when the model cannot return a schema-valid graph."""


async def parse_sketch_image(
    image_bytes: bytes,
    mime_type: ImageMimeType | None = None,
    provider: GeminiProvider | None = None,
) -> DirectedGraph:
    detected_mime = validate_image_bytes(image_bytes, mime_type)
    gemini = provider or GeminiProvider()
    prompt = PARSE_PROMPT

    for attempt in range(2):
        output = await gemini.generate_json(
            prompt,
            [(image_bytes, detected_mime)],
            GRAPH_RESPONSE_SCHEMA,
        )
        try:
            return DirectedGraph.model_validate_json(output)
        except ValueError as exc:
            if attempt == 0:
                prompt += (
                    "\nThe previous response failed local schema validation. Re-read the image and "
                    "return a corrected graph."
                )
                continue
            details = _validation_summary(exc)
            raise GraphParseError(
                f"Gemini did not return a valid graph after one correction attempt: {details}"
            ) from None

    raise GraphParseError("Gemini did not return a valid graph")


def _validation_summary(error: Exception) -> str:
    if isinstance(error, ValidationError):
        issues = error.errors(include_input=False)
        fields = ", ".join(str(issue.get("loc", "graph")) for issue in issues[:4])
        return f"invalid fields: {fields or 'graph'}"
    return "response was not valid JSON"
