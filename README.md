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

## Run the MCP Server

Phase 4's live parse-to-wiring and two-client checks are recorded in
[the verification report](docs/phase4-status.md), with [client evidence](docs/evidence/phase4/README.md).

If the primary model returns HTTP 500, 502, 503, or 504, parsing and visual diff
fall back once to `gemini-3.5-flash-lite` with the same images and schema.
`GEMINI_FALLBACK_MODEL` overrides that model; an empty value disables fallback.
Both models share the same local request budget, including SDK retries. Quota
errors (429 or the local cap), invalid requests, and authentication errors stop
the call without fallback.

The server loads `.env` from the working directory without overriding existing environment variables. `.env` and the local `.sketchscaffold/` request ledger are ignored by Git. Gemini requests are limited to 5 per rolling minute and 20 per rolling 24 hours, including failures and correction retries. Each HTTP attempt, including SDK retries, reserves quota before transmission. Server processes launched from the same directory share the persistent SQLite ledger; usage by other applications sharing the API key is not tracked.

The Phase 4 MCP server exposes `parse_sketch`, `generate_compose`, `run_wiring_checks`, and `get_round_trip_diff` over stdio:

The server also advertises MCP logging. Clients can set a per-session threshold
with `logging/setLevel` (default `info`). Tool start/completion events arrive as
`notifications/message`; exceptions emit `error`, and a failed wiring report
emits `warning`. The `sketchscaffold` logger sends tool names, event types, counts,
status, and exception class names. It omits images, labels, credentials, raw
exception messages, provider responses, and container output. Docker output stays
in the explicit wiring result's `logs` field; Python stderr logging stays separate.
Restart the server and reconnect the client to refresh the advertised capability.
Verified with a real stdio client and Inspector's **Logs** tab:
[protocol evidence](docs/evidence/mcp-logging.json),
[Inspector screenshot](docs/evidence/mcp-logging.png). Inspector's **Console** tab
continues to show stderr separately.

```powershell
$env:GEMINI_API_KEY = "your-server-side-key"
python -m sketchscaffold.server
```

The `sketchscaffold-mcp` entry point is also available after installing the project. `GEMINI_MODEL` optionally overrides the default `gemini-3.8-flash` model. The server accepts PNG, JPEG, or WebP images up to 12 MiB and validates image dimensions and model output before returning a graph. Gemini calls use structured JSON output and disable interaction storage with `store=false`. Images are still sent to Google's Gemini API for processing; do not send sensitive diagrams unless your data-handling requirements permit that use.

`run_wiring_checks` executes the restricted local Docker shim. It is intended for local development only; the hosted preview must not execute generated stacks. A live parse-to-wiring run requires Docker and a valid server-side `GEMINI_API_KEY` with access to the configured model.

Phase 3 generates Compose through a strict Pydantic allowlist and keeps Docker access in the restricted shim. The generated stack has no host-published ports, uses an internal network and pinned images, and limits container resources. Redis and Postgres use named data volumes mounted at `/data`; the Postgres volume is a bounded local tmpfs, and teardown removes test volumes. The local database credentials in generated files are fixed demo values; never reuse them for production data. The wiring stub image is published separately by the `Publish wiring stub image` workflow and must be available as `ghcr.io/madhesh4124/sketchscaffold-stub:0.1.0` before a local wiring run. The hosted preview will not execute generated stacks.

## Pipeline and Limits

The service parses sketch images into an allowlisted Pydantic graph, generates Compose configuration, renders the graph for a VLM diff against the original sketch, and exposes parse, generate, local wiring-check, and diff operations through one MCP server. Local execution is isolated behind a restricted Docker shim; a hosted demo should show a Compose preview and must not execute generated stacks.

V1 supports FastAPI stubs, Redis, and Postgres, with `http-call`, `tcp-dep`, and `db-connection` edges. Local wiring checks exercise those declared connections and report **Compose wiring validated** when they pass. This reports Compose connectivity, not whether the drawn architecture is correct.

## Security and Data

Do not commit credentials, proprietary diagrams, customer data, or employer code. Keep provider keys server-side. The hosted demo will include quota controls and pre-parsed examples; avoid uploading sensitive diagrams there. Generated Compose must follow the allowlist documented in the project specification.

## Evaluation

Evaluation will report node and edge F1, round-trip diff precision, Compose wiring pass rate, and schema safety. CI evaluation must use cached VLM outputs rather than spend live API quota.

Phase 2 currently includes 15 generated and 5 mined Excalidraw scenes. The mined subset preserves source scenes, repository commit references, MIT license texts, and explicit graph annotations. Every arrow in each included source scene must be bound at both endpoints; arrows outside the annotated supported subgraph are retained in the scene but omitted from graph ground truth. The initial mined set is intentionally five samples because eligible permissively licensed diagrams with complete arrow bindings were limited during the audit.
