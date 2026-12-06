# SketchScaffold

SketchScaffold turns an architecture sketch image into a validated graph, a hardened Docker Compose preview, and a visual comparison that can surface parsing mistakes. Live input is a PNG, screenshot, or whiteboard photo; `.excalidraw` JSON is used only to prepare evaluation ground truth and rendered test images.

## Web workbench

**[Open the live demo](https://sketchscaffold-407023111120.asia-south1.run.app)**

The preview app includes a Gemini Flash Lite / MiniMax model switch, drag-and-drop
image input, graph and Compose previews, a single visual comparison, JSON graph
correction, and Compose download. The selection applies to the next live parse
or comparison, with model fallback disabled. Existing results retain their
recorded provider/model. Four saved examples work without keys or API calls.

```powershell
# Local preview; saved examples work immediately.
python -m sketchscaffold.web

# Enable live calls with server-side keys in your ignored .env.
$env:DEMO_LIVE_ENABLED = "1"
python -m sketchscaffold.web
```

Open [localhost:8080](http://localhost:8080). Live parsing sends the image to the
chosen provider; use only public/non-sensitive sketches in the hosted demo.
Manual edits regenerate artifacts without another model call and clear the
previous diff. Visual claims still require review; generated Compose is a preview.
The web app has no Docker execution route.

The web demo adds a shared limit of 20 actual VLM transport attempts per rolling
day, 5/minute, and a client limit of 2 live operations/minute. Corrections, failed
transmissions, and SDK retries consume the cap; no refunds or provider fallback.
Provider-specific budgets remain enforced. SQLite persists local demo limits;
Cloud Run requires Firestore so restarts/revisions cannot reset the hosted cap.
Budget-store errors stop live transmission. Saved examples remain available.

See [deployment and release status](docs/phase6-status.md). Install `.[cloud]`
for Firestore support. Cloud Run consumes server keys from Secret Manager; the
container build allowlist excludes `.env`, local ledgers, and evaluation caches.
Sanitized JSON request traces go to stderr/Cloud Logging, and `/metrics` exposes
bounded operation/status counters. Images and graph labels are not logged by the
app. Google Cloud's infrastructure request logs may include network metadata.

## Development Setup

Requires Python 3.10 or newer, Node.js 22 or newer for rendering evaluation images,
[Graphviz](https://www.graphviz.org/download/) for round-trip graph renders, and
Docker Desktop running for local wiring checks. Install Graphviz with
`winget install Graphviz.Graphviz` on Windows, `sudo apt-get install graphviz` on
Ubuntu, or `brew install graphviz` on macOS. Reopen the terminal so `dot` is on
PATH, or set `GRAPHVIZ_DOT` to the full path of `dot.exe`/`dot`.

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

`run_wiring_checks` executes the restricted local Docker shim. It is intended for
local development only; the hosted preview must not execute generated stacks.
A live parse-to-wiring run requires Docker and a server-side key for the selected provider.

### NVIDIA NIM and provider selection

The parser and visual diff share a provider interface. With `VLM_PROVIDER=auto`
(the default), Gemini is tried first. If its local budget is exhausted, its key
is missing, or both Gemini models finish with a transient 500/502/503/504 error,
the request can use NVIDIA when `NVIDIA_API_KEY` is configured. Upstream
400/401/403/429 errors stop the request. Explicit `gemini` and `nvidia` selection
are also available; keys stay server-side. See [.env.example](.env.example).

NVIDIA requests use the fixed HTTPS endpoint
`https://integrate.api.nvidia.com/v1/chat/completions`. The default NVIDIA parse model
is `minimaxai/minimax-m3.1-flash`, with one transient-error fallback to
`z-ai/glm-5.3-flash`. `NVIDIA_MODEL` and `NVIDIA_FALLBACK_MODEL` select from the
supported models; an empty fallback disables it. All NVIDIA models share a
separate persistent **local** budget of 10 requests/minute and 100/rolling day.
These are application limits, not a guarantee of NVIDIA account capacity.
Each attempt reserves budget before transmission, and 429 never triggers model
fallback or automatic retries.

Diff selection is independent: `VLM_DIFF_PROVIDER` / `VLM_DIFF_MODEL` override
that task. `NVIDIA_DIFF_MODEL` overrides the NVIDIA diff branch separately from
`NVIDIA_MODEL`; without an override it retains the configured NVIDIA model.
Parse equivalents are `VLM_PARSE_PROVIDER` /
`VLM_PARSE_MODEL`. Configure provider/model together when overriding a task.

| NVIDIA model | Image pipeline | JSON handling |
|---|---|---|
| `minimaxai/minimax-m3.1-flash` | PNG/JPEG/WebP | Requests JSON schema; validates locally |
| `z-ai/glm-5.3-flash` | PNG/JPEG/WebP | Requests JSON schema; validates locally |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | PNG/JPEG | Prompted JSON; validates locally, one correction retry |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | Text only; rejected before image transmission | Adapter supports text requests |

Nano Omni's hosted endpoint does not support schema-constrained output. Its
reasoning output is disabled with `chat_template_kwargs.enable_thinking=false`
so the content contains the final answer. Its first smoke response used invalid
IDs; the parser now explicitly states the ID rules. Local validation remains
mandatory for every provider. Source capability references and live results:
[NVIDIA verification](docs/nvidia-status.md).

```powershell
# Use Nano Omni parsing in the MCP server; the diff task has its own model selection.
$env:VLM_PROVIDER = "nvidia"
$env:NVIDIA_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
python -m sketchscaffold.server

# Bounded parallel evaluation; one provider instance per sample, shared quota.
python -m eval.collect --provider nvidia --model minimaxai/minimax-m3.1-flash --sample generated_04 --sample generated_05 --workers 2 --wiring

# Explicit live capability probe; ordinary tests never run this command.
python -m eval.probe_nvidia --model nvidia/nemotron-3-nano-omni-30b-a3b-reasoning
```

NVIDIA images are sent to NVIDIA's hosted trial service. The client does not
claim a storage opt-out equivalent to Gemini's `store=false`. Use only public or
otherwise permitted images, and review the linked provider terms for your use.

Phase 3 generates Compose through a strict Pydantic allowlist and keeps Docker access in the restricted shim. The generated stack has no host-published ports, uses an internal network and pinned images, and limits container resources. Redis and Postgres use named data volumes mounted at `/data`; the Postgres volume is a bounded local tmpfs, and teardown removes test volumes. The local database credentials in generated files are fixed demo values; never reuse them for production data. The wiring stub image is published separately by the `Publish wiring stub image` workflow and must be available as `ghcr.io/madhesh4124/sketchscaffold-stub:0.1.0` before a local wiring run. The hosted preview does not execute generated stacks.

## Pipeline and Limits

The service parses sketch images into an allowlisted Pydantic graph, generates Compose configuration, renders the graph for a VLM diff against the original sketch, and exposes parse, generate, local wiring-check, and diff operations through one MCP server. Local execution is isolated behind a restricted Docker shim; a hosted demo should show a Compose preview and must not execute generated stacks.

V1 supports FastAPI stubs, Redis, and Postgres, with `http-call`, `tcp-dep`, and `db-connection` edges. Local wiring checks exercise those declared connections and report **Compose wiring validated** when they pass. This reports Compose connectivity, not whether the drawn architecture is correct.

## Security and Data

Do not commit credentials, proprietary diagrams, customer data, or employer code. Keep provider keys server-side. The hosted demo includes quota controls and pre-parsed examples; avoid uploading sensitive diagrams there. Generated Compose must follow the allowlist documented in the project specification.

## Evaluation

The post-Phase-5 accuracy iteration adds exact-label/arrow parsing rules,
structured diff claims, deterministic graph-consistency checks, ID-labeled
polyline renders and task-specific model selection. MiniMax completed seven
selected diagnostic outcomes: node F1 **94.7%**, edge F1 **83.0%**, versus
46.2%/20.8% on those same historical cases. The diff filter removed four
contradictory flags; raw precision was 1/9 and retained precision 1/5, so diff
quality still needs work. GLM completed only two parses before transport
timeouts; its comparison remains incomplete. These selected results do not
replace the full 20-sketch baseline or establish a general model ranking.
[Implementation, limitations and comparison evidence](docs/accuracy-v3-status.md).

A matched seven-case parse diagnostic compares Gemini Flash Lite with MiniMax:
Gemini node/edge F1 is **75.9%/74.1%**, MiniMax **94.7%/83.0%**. Both have 100%
node F1 on the five generated cases. MiniMax reuses frozen responses; Gemini
uses new calls with identical prompts/inputs and disabled fallback. This selected
diagnostic does not replace the full baseline or compare visual-diff quality.
[Protocol, subset results and limitations](docs/gemini-minimax-status.md).

Run from the repository root with the virtual environment active:

```powershell
# Offline: no API key, provider calls, Docker execution, or Graphviz required.
python -m eval.run
python -m eval.fault_injection

# Offline replay of the separate matched Gemini/MiniMax parse diagnostic.
python -m eval.compare_providers

# Require every frozen outcome, reviewed v2 diffs and recorded wiring.
python -m eval.run --require-complete --require-diff-version visual-v2-graph-context --require-wiring-pass

# Explicit live collection, within the shared 5/minute and 20/rolling-day cap.
# Each new sample normally needs two requests; invalid responses/fallbacks can cost more.
python -m eval.collect --sample generated_02 --model gemini-3.5-flash-lite --wiring
```

Collection resumes completed stages and stops on provider/quota errors without
changing the cap. Omit `--sample` to continue through the dataset, or repeat it
to select several samples. `--wiring` executes local stacks through the existing
shim and tears them down. Replaying cached evaluation executes neither Docker
nor the provider. CI compares the replayed report with the committed baseline;
update the report intentionally after collecting evidence.

Use `--wait-for-quota` to wait for local minute capacity; it never waits out a
daily cap or retries HTTP 429. `--continue-on-model-error` preserves rejected
responses while continuing other samples. A bounded-retry schema rejection is
a measured failure in F1, with downstream execution skipped. `--refresh-diff`
archives old diff/review/render evidence and reuses the parsed graph/wiring;
rejected parses are preserved. Use another `--cache-dir` for new model comparisons
so the final evaluation remains reproducible.

Reports: [cached metrics](eval/results/cached.md) and
[Phase 5 status and failure analysis](docs/phase5-status.md). Current live parser
coverage is **20/20**: node F1 **72.5%**, edge F1 **47.1%**, diff precision
**40% (4/10 flags)**, wiring **18/18**, and Compose schema safety **18/18**.
Two schema-rejected parses are counted against F1 and never executed.
Generated-only F1 is 85.2% for nodes and 59.3% for edges; mined-only F1 is 46.2%
and 24.5%. Accuracy remains limited, particularly for dense arrows, caption
differences and annotated subgraphs of larger mined diagrams.

Results identify every provider/model and include per-model/subset aggregates;
different subsets are not a controlled model comparison. Codex adjudicated
all current flags against source images and ground truth, with exact claim text
and evidence notes; independent human review is not claimed. The
[separate Nano Omni report](eval/results/nvidia-omni.md) repeats one sketch and is
excluded from headline coverage. The original controlled experiment remains at
2/4 correct claims; the v2 GLM controlled test caught 3/3 seeded errors
including a missing database and reversed HTTP arrow. Explicit correction,
zero-call regeneration and corrected local wiring are recorded in the
[Phase 5 report](docs/phase5-status.md). **Phase 5 is complete**, with the observed
model failures retained and documented.

Node matching uses case/punctuation-normalized labels and exact service kinds,
independent of parser-generated IDs. A trailing kind token is ignored because
generated sketches display kinds below labels. Matching is one to one; repeated
labels prefer identical IDs, then sorted IDs. Edges require matched endpoints,
direction, and exact type. Metrics are micro-averaged over recorded samples;
invalid recorded parses count as false negatives, missing samples remain
unmeasured, and two empty edge sets have F1 1.0.

Diff precision counts explicit claims in `missed_nodes`, `extra_nodes`, and
`misread_arrows`. It excludes uncertain observations and summaries. For flagged
claims, collection writes `<id>.review.template.json`; copy it to
`<id>.review.json`, fill in the reviewer and each `real_error` boolean with an
evidence note after comparing the original, graph, and ground truth. `null`
means unreviewed. Input, graph, render, Compose, and review hashes reject stale
evidence. A perfect no-claim report never implies 100% diff precision.

Phase 2 currently includes 15 generated and 5 mined Excalidraw scenes. The mined subset preserves source scenes, repository commit references, MIT license texts, and explicit graph annotations. Every arrow in each included source scene must be bound at both endpoints; arrows outside the annotated supported subgraph are retained in the scene but omitted from graph ground truth. The initial mined set is intentionally five samples because eligible permissively licensed diagrams with complete arrow bindings were limited during the audit.

The mined graphs annotate supported subgraphs of larger scenes, including some
service-kind mappings that are not explicit in the image. Report mined results
with that limitation; do not treat decorative or unsupported nodes as confirmed
parser errors merely because they are absent from these annotations.

## Correct and Regenerate

Live diffs now return `schema_version="structured-v1"` with structured node/arrow
claims. `discarded_claims` retains suppressed payloads/reasons; `model_summary`
is unverified model prose, while `summary` describes the locally retained counts.
Claim consistency with the graph does not prove source-image correctness.
Legacy string reports are supported for frozen replay only.

The diff is advisory. Inspect its concrete claims beside the original image,
edit the graph JSON, then regenerate without another VLM call:

```powershell
New-Item -ItemType Directory -Force .sketchscaffold | Out-Null
Copy-Item docs/phase4-parsed.json .sketchscaffold/edited.json
# Edit .sketchscaffold/edited.json against the original image and diff report.
python -m sketchscaffold.review --graph .sketchscaffold/edited.json --image eval/generated/images/generated_01.png --output .sketchscaffold/review
```

The command validates the edited graph and produces `graph.json`, `graph.dot`,
`rendered.png`, `compose.yaml`, and service `config.json`. It saves the optional
original image bytes as `original.image`. It makes no API calls and executes no
stack. The MCP `generate_compose` tool also accepts the edited graph. V1 has no
automatic correction loop. The web workbench includes the JSON edit box and
zero-call regeneration.
