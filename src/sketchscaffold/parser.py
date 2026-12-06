"""Parse sketch images into the validated allowlisted graph."""

from __future__ import annotations

from pydantic import ValidationError

from sketchscaffold.images import ImageMimeType, validate_image_bytes
from sketchscaffold.llm import JsonProvider, create_provider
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

PARSE_VERSION = "parse-v2-verbatim-arrows"

PARSE_PROMPT = """Read the architecture sketch image and extract its service graph.
Only create clearly drawn services. Supported kinds are fastapi, redis, and postgres.
Use concise lowercase ids based on visible labels, and preserve each visible service label.
Preserve labels verbatim, including every number, suffix, and index: for example
Worker API 2 is not Worker API, and Cache 1 is not Cache 2. Do not append kind metadata
to the label when it is printed separately. Do not paraphrase labels or expand acronyms.
Each id must start with a lowercase letter and use only lowercase letters, digits,
hyphens or underscores (no spaces); use these exact ids in edge source/target fields.
First identify the supported nodes, keeping each assigned id fixed throughout the response.
For each arrow, trace the entire stroke from its tail to its arrowhead, including bends
and crossings, before emitting source -> target. A crossing is not a junction. Ignore
decorative lines and arrows with unclear endpoints or arrowheads; do not guess from layout.
Use only http-call, tcp-dep, or db-connection. http-call joins FastAPI to FastAPI.
db-connection goes from FastAPI to Redis or Postgres. tcp-dep starts at FastAPI.
Honor an explicit supported edge-type label. Otherwise FastAPI -> Redis/Postgres defaults
to db-connection, unless visibly labeled raw TCP, tcp-dep, socket-connect or healthcheck.
Use tcp-dep for an explicitly raw TCP dependency; use http-call for a clearly HTTP/API
call between FastAPI services. Never emit http-call targeting Redis or Postgres.
Do not force unsupported services into the allowlist: ignore clearly drawn object stores,
S3, SQS, other queues, users, external SaaS, hardware and wallets rather than relabeling
them as FastAPI, Redis or Postgres. Do not emit edges incident to ignored nodes.
Do not invent nodes or edges. If an arrow or service kind is unclear, omit it.
Return only the requested structured result."""


class GraphParseError(ValueError):
    """Raised when the model cannot return a schema-valid graph."""


async def parse_sketch_image(
    image_bytes: bytes,
    mime_type: ImageMimeType | None = None,
    provider: JsonProvider | None = None,
) -> DirectedGraph:
    detected_mime = validate_image_bytes(image_bytes, mime_type)
    vlm = provider or create_provider()
    prompt = PARSE_PROMPT

    for attempt in range(2):
        output = await vlm.generate_json(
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
                    "return a corrected graph. Invalid fields: " + _validation_summary(exc)
                )
                continue
            details = _validation_summary(exc)
            raise GraphParseError(
                f"VLM did not return a valid graph after one correction attempt: {details}"
            ) from None

    raise GraphParseError("VLM did not return a valid graph")


def _validation_summary(error: Exception) -> str:
    if isinstance(error, ValidationError):
        issues = error.errors(include_input=False)
        fields = "; ".join(
            f"{issue.get('loc', 'graph')}: {issue['msg'][:200]}" for issue in issues[:4]
        )
        return f"invalid fields: {fields or 'graph'}"
    return "response was not valid JSON"
