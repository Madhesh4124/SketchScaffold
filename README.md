# SketchScaffold

SketchScaffold turns an architecture sketch image into a validated graph, a hardened Docker Compose preview, and a visual comparison that can surface parsing mistakes. Live input is a PNG, screenshot, or whiteboard photo; `.excalidraw` JSON is used only to prepare evaluation ground truth and rendered test images.

## Development Setup

Requires Python 3.10 or newer, Node.js 22 or newer for rendering evaluation images, and Docker Desktop running for local wiring checks.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Run the current checks with `pytest` and `ruff check .`. To regenerate the evaluation data, activate the virtual environment and run `npm install` followed by `npm run eval:generate`.

Phase 3 generates Compose through a strict Pydantic allowlist and keeps Docker access in the restricted shim. The generated stack has no host-published ports, uses an internal network and pinned images, and limits container resources. Redis and Postgres use named data volumes mounted at `/data`; the Postgres volume is a bounded local tmpfs, and teardown removes test volumes. The local database credentials in generated files are fixed demo values; never reuse them for production data. The wiring stub image is published separately by the `Publish wiring stub image` workflow and must be available as `ghcr.io/madhesh4124/sketchscaffold-stub:0.1.0` before a local wiring run. The hosted preview will not execute generated stacks.

## Planned Architecture

The service will parse sketch images into an allowlisted Pydantic graph, generate Compose configuration, render the graph for a single-pass VLM diff against the original sketch, and expose parse, generate, local wiring-check, and diff operations through one MCP server. Local execution is isolated behind a restricted Docker shim; the hosted demo will show a Compose preview and will not execute generated stacks.

V1 supports FastAPI stubs, Redis, and Postgres, with `http-call`, `tcp-dep`, and `db-connection` edges. Local wiring checks exercise those declared connections and report **Compose wiring validated** when they pass. This reports Compose connectivity, not whether the drawn architecture is correct.

## Security and Data

Do not commit credentials, proprietary diagrams, customer data, or employer code. Keep provider keys server-side. The hosted demo will include quota controls and pre-parsed examples; avoid uploading sensitive diagrams there. Generated Compose must follow the allowlist documented in the project specification.

## Evaluation

Evaluation will report node and edge F1, round-trip diff precision, Compose wiring pass rate, and schema safety. CI evaluation must use cached VLM outputs rather than spend live API quota.

Phase 2 currently includes 15 generated and 5 mined Excalidraw scenes. The mined subset preserves source scenes, repository commit references, MIT license texts, and explicit graph annotations. Every arrow in each included source scene must be bound at both endpoints; arrows outside the annotated supported subgraph are retained in the scene but omitted from graph ground truth. The initial mined set is intentionally five samples because eligible permissively licensed diagrams with complete arrow bindings were limited during the audit.
