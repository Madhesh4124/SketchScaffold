# SketchScaffold

SketchScaffold turns an architecture sketch image into a validated graph, a hardened Docker Compose preview, and a visual comparison that can surface parsing mistakes. Live input is a PNG, screenshot, or whiteboard photo; `.excalidraw` JSON is used only to prepare evaluation ground truth and rendered test images.

## Development Setup

Requires Python 3.10 or newer and Docker Desktop for future local wiring checks.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The application entry points and test commands will be added as implementation proceeds. CI is configured to check Python lint and compilation.

## Planned Architecture

The service will parse sketch images into an allowlisted Pydantic graph, generate Compose configuration, render the graph for a single-pass VLM diff against the original sketch, and expose parse, generate, local wiring-check, and diff operations through one MCP server. Local execution is isolated behind a restricted Docker shim; the hosted demo will show a Compose preview and will not execute generated stacks.

V1 supports FastAPI stubs, Redis, and Postgres, with `http-call`, `tcp-dep`, and `db-connection` edges. Wiring checks report Compose connectivity, not whether the drawn architecture is correct.

## Security and Data

Do not commit credentials, proprietary diagrams, customer data, or employer code. Keep provider keys server-side. The hosted demo will include quota controls and pre-parsed examples; avoid uploading sensitive diagrams there. Generated Compose must follow the allowlist documented in the project specification.

## Evaluation

Evaluation will report node and edge F1, round-trip diff precision, Compose wiring pass rate, and schema safety. CI evaluation must use cached VLM outputs rather than spend live API quota.
