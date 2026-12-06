# Decisions

Record material design choices, evaluation fixes, safety decisions, quota decisions, and scope cuts here.

## 2026-12-06: Address the e135575 verification review

Align graph IDs/endpoints to Compose's existing 63-character bound, guard lazy
Firestore client creation with a lock, name the model group through its visible
label, and block live comparison until JSON edits are applied or reverted.
Keep the editor stable during in-flight operations. Preserve all frozen metrics.

Inspection confirmed that GenAI 2.33.0 does not close a custom synchronous HTTPX
transport when its SDK client is closed. The provider now explicitly owns and
closes resources it creates; initialization failures also release the transport.
An injected SDK client stays owned by its caller. Web cleanup uses this public
provider lifecycle rather than reaching into SDK private attributes.

Firestore document TTL remains an explicitly documented optional retention
improvement; no active ledger is deleted or reset. Record the user-provided
review and actual fixes without inventing an independent reviewer, PR screenshot,
recorded video, or completed release. Evidence: `docs/review-e135575.md`.

## 2026-12-06: Preview web workbench with explicit model choice

The user requested Phase 6 with a model toggle, then explicitly authorized a new
GCP project and the specific hosted resources. Keep the Python pipeline and serve
a buildless, responsive FastAPI workbench. Restrict the UI to the compared Gemini
Flash Lite and MiniMax models; validate a choice per request and disable fallback
so the selected model cannot silently change. Keep cached attribution immutable.
Expose parse, diff and zero-call regeneration only; Docker remains local.

Package four frozen examples with their genuine model errors. Use actual
transport-hook reservations for a combined 20/rolling-day hosted cap, persisted
transactionally in Firestore. Preserve the existing provider caps. Keep inputs
and labels out of traces; use bounded operation/status metrics and sanitized JSON
events. Build/upload contexts allow only app source and required packaging files.

Use the new `sketchscaffold-4124` project, Mumbai region, a non-root container,
Secret Manager keys and a scoped runtime identity. The user noted promotional
credits hiding budget alerts: exclude all credits from an INR 100 project budget.
The alert is not a spending limit. Additional build-account privileges were
rejected; use owner CLI image upload and leave CI deployment identity unconfigured.
Evidence: `docs/phase6-status.md`, deployment script, web tests and cloud records.

## 2026-12-06: Matched Gemini and MiniMax parse diagnostic

The user requested a Gemini/MiniMax comparison before publishing the current
project. Freeze seven diagnostic IDs and input/prompt/schema hashes before new
Gemini Flash Lite calls; reuse the seven frozen MiniMax outcomes under the same
parser protocol. Disable fallback and use a separate Gemini cache, preserving
all existing baselines and rejected responses. Keep provider defaults unchanged.

Gemini measured seven schema-valid outcomes with node/edge F1 75.9%/74.1%;
MiniMax's seven outcomes (six valid) score 94.7%/83.0%. Generated-only node F1
is 100% for both, with edge F1 93.0%/95.2%. Selected failure cases, mined
annotation limitations and different collection dates prevent a general model
ranking. This parse-only check does not compare visual diff or execution.

Evidence: `docs/gemini-minimax-status.md`, `eval/comparisons/gemini-minimax/`,
raw Gemini/MiniMax caches, and the offline `eval.compare_providers` CI replay.

## 2026-12-04: Structured claim safeguards and a separate accuracy experiment

**Context:** The user identified exact-label cascades into edge F1, model
selection bias in the heterogeneous benchmark, ambiguous parsing instructions
and contradictory free-text diff claims.

**Decision:** Preserve the Phase 5 baseline and scorer. Add verbatim numeric-label
and arrow tracing/type/unsupported-service rules to the one-pass parser. Defer
the optional two-stage parser to avoid conflating a doubled call budget with
prompt/model changes in this comparison. Use structured claims and local graph
consistency checks with zero extra VLM calls. Keep every discarded claim for
audit and report raw/retained precision separately; never claim that graph
consistency establishes visual truth. Display canonical IDs and use polylines;
do not adopt orthogonal routing with known edge-label limitations.

Add independent parse/diff model configuration, with GLM as an explicit diff
candidate rather than a promoted default. Pin legacy cached CI to its actual prompt version. Freeze a seven-case
diagnostic comparison across MiniMax and GLM before requesting new responses;
disable fallback and use separate cache directories. The first NVIDIA HTTP 429
stopped collection. After a cooldown, an explicit same-model retry succeeded;
complete MiniMax with batch pacing and unchanged quotas. GLM produced two valid
parses before diff and parse-only transport timeouts. Preserve partial coverage
and do not substitute fallback responses or claim a completed model ranking.

**Evidence:** `docs/accuracy-v3-status.md`, `eval/comparisons/accuracy-v3/plan.json`,
comparison results and provider error records. MiniMax's seven outcomes yield
94.7% node / 83.0% edge F1 versus matched historical 46.2% / 20.8%. Generated and
mined results remain separate. Four graph-contradictory diff claims were removed,
changing raw 1/9 precision to retained 1/5; remaining unsupported-service claims
and a missed reversal show the filter is insufficient. GLM's two perfect parses
do not establish superiority on the seven-case plan; its structured seeded check
timed out. The selected diagnostic is not a holdout. The 20-case baseline is unchanged.

## 2026-12-04: Complete Phase 5 with preserved failures and source-grounded diff

**Context:** The user explicitly requested full Phase 5 completion. NVIDIA made
the remaining public examples measurable, but availability did not guarantee
correct graphs or visual comparisons.

**Decision:** Measure all 20 examples and preserve rejected outputs as failures
in headline F1. Completeness measures recorded outcomes, not perfect model
accuracy: failed schema parses are measured rejections with downstream work
skipped, while accepted graphs require generated Compose, diff review and wiring.
CI separately requires zero unsafe generation, current diff evidence and passing
recorded wiring. This prevents either hiding failed parses or endlessly rerunning
them until a successful result replaces the failure.

Supply canonical parsed JSON with the two diff images to reduce model confusion
about its own rendered graph. Re-evaluate the five legacy diffs with that prompt,
archive their original reports/reviews/renders, and retain the original parsed
graphs and wiring. The final 18 accepted diffs all use visual-v2-graph-context.
Adjudicate claims against source images and ground truth with explicit notes;
do not represent Codex adjudication as independent human review.

The clean controlled GLM test detects 3/3 seeded differences; the original dense
Flash Lite test remains at 2/4 and a dense GLM follow-up timed out. Record those
limits without claiming a universal accuracy fix. Explicit manual correction,
zero-call regeneration and corrected local wiring are demonstrated.

Track AGENTS.md, DECISIONS.md and the evidence pack by removing their ignore
rules; these required project records should accompany the implementation.
Keep local specification/planning files ignored. The cached CI workflow and
equivalent local checks satisfy the Phase 5 CI requirement; do not invent a
remote workflow run or require publication approval to complete local evaluation.

**Evidence:** `docs/phase5-status.md`, `eval/results/cached.json`, all 20 raw
cache records, reviewed claims, `docs/evidence/phase5/graph-context-glm/` and
153 offline tests. Final metrics: node F1 72.5%, edge F1 47.1%, diff precision
4/10, wiring 18/18, schema safety 18/18; two rejected parses never ran.

## 2026-12-04: NVIDIA vision fallback and capability-aware routing

**Context:** The user supplied a server-side NVIDIA_API_KEY and requested MiniMax
M3.1 Flash, GLM 5.3 Flash, Nemotron Lightning, and later Nano Omni. The image
pipeline needs original pixels and structured graph/diff output.

**Decision:** Add a shared JSON-provider interface and NVIDIA chat-completions
adapter. Keep MiniMax/GLM/Nano Omni as image-capable choices; reject text-only
Lightning before image transmission. Nano Omni has no hosted structured-output
support, so omit response_format, suppress reasoning output and validate JSON
locally with the existing bounded retry. Explicitly state node-ID syntax after
the first Omni smoke output failed that rule. Keep Gemini's budget unchanged and
give all NVIDIA models one independent local 10/minute, 100/rolling-day ledger.
Auto routing permits distinct-provider fallback on local exhaustion/missing
configuration/final transient 5xx, but stops on upstream auth, invalid requests
and 429. Permit two concurrent evaluation samples; preserve actual provider/model
attribution and separate repeated-model comparison caches.

**Evidence:** `docs/nvidia-status.md` links ten live requests and local wiring.
MiniMax and Omni still hallucinate diff claims; do not call this a quality fix.
Main coverage rises from 1/20 to 3/20, with 148 offline tests passing. Phase 5
remains open with 17 unique sketches unmeasured and human review pending.

## 2026-12-04: Phase 5 honest cached evaluation and Graphviz rendering

**Context:** The Phase 4 grid renderer could obscure dense or opposing arrows.
There was no scored evaluation runner, and only two requests remained under the
existing rolling cap. IDs chosen by a parser differ from ground truth IDs; kind
text printed below generated node labels can be appended to labels by the model.

**Options considered:** Keep the grid and compare IDs, manufacture caches from
truth, relax the quota, or use routed renders and content-bound real evidence
with explicit missing-data coverage.

**Decision:** Use Graphviz DOT/PNG with literal escaped labels and bounded render
time; require its system executable. Score normalized label/kind matches one to
one, then exact directed typed edges. Reuse the Phase 4 live parse/wiring record,
spend the remaining two calls on a natural diff and a separate controlled error
experiment, and leave Phase 5 in progress at 1/20 natural samples. Never fill
missing live samples with truth. CI replays cached evidence without keys or
Docker and compares a recorded report. Edits regenerate artifacts without an
automatic VLM correction loop.

**Failure and fix evidence:** The controlled diff correctly found the missing
cache and one missing edge, invented two typed-edge claims, and missed a reversed
HTTP arrow (2/4 claim precision). Keep this failure open and separate from the
headline parser metric. Quota remains 5/minute and 20/rolling day. Review hashes,
render/graph/input hashes, explicit null precision for no claims, and rejection
tests prevent stale or misleading results. See `docs/phase5-status.md`,
`docs/evidence/phase5/`, and `eval/results/cached.md`.

## 2026-12-02: Project foundation and target repository

**Context:** The target GitHub repository is empty. The approved product scope is in `SketchScaffold_final_spec.md`.

**Options considered:** Begin implementation without a repeatable Python package and CI setup, or establish the foundation before pipeline work.

**Decision:** Use a `src/` Python package, `pyproject.toml`, Ruff, and GitHub Actions as the initial development baseline. Require Python 3.10 or newer to match the available local Python and planned Pydantic/FastAPI stack.

**Evidence:** `README.md`, `pyproject.toml`, and `.github/workflows/ci.yml`.

## 2026-12-03: Phase 2 evaluation set and render compatibility

**Context:** Phase 2 targets roughly 30 labeled sketches, including about 15 mined diagrams. During the source audit, only five candidate scenes met the permissive-license and complete-arrow-binding requirements and mapped cleanly to the narrow graph schema. The official Excalidraw CLI also rejects negative arrow dimensions found in two original mined scenes.

**Options considered:** Relax licensing or arrow-binding requirements, normalize the source files, omit their rendered images, or document a smaller mined sample and normalize temporary copies only for rendering.

**Decision:** Keep the 15 generated and five mined examples (20 total); preserve the source license and binding requirements. Record the 20-example dataset as a scope reduction. Render temporary copies with negative arrow dimensions normalized while retaining absolute arrow point positions. Never modify source scenes to satisfy the renderer.

**Evidence:** `eval/mined/manifest.json`, `eval/mined/licenses/`, `eval/render_scenes.mjs`, the 20 PNG files under `eval/generated/images/` and `eval/mined/images/`, and Phase 2 tests (18 passed).

## 2026-12-03: Phase 3 Compose and local wiring boundary

**Context:** Generated Compose is executable configuration derived from graph input, and the approved scope requires Docker to be accessible only through a four-operation shim.

**Decision:** Validate every Compose document with a strict Pydantic allowlist before writing or running it. Use fixed version-tagged FastAPI, Redis, and Postgres images; an internal-only network; bounded memory, CPU, and PID settings; read-only roots; dropped capabilities; and per-service named data mounts only at `/data`. Publish the wiring stub separately so the shim never builds or mounts source code. Bind no host ports in the generated local-check stack. Use disposable local demonstration database credentials and tear down named volumes after checks.

**Evidence:** `src/sketchscaffold/compose_models.py`, `src/sketchscaffold/compose.py`, `src/sketchscaffold/docker_shim.py`, `src/sketchscaffold/wiring.py`, `docker_stub/`, `.github/workflows/publish-stub.yml`, 37 passing tests, and a full local run that validated HTTP, TCP, Redis, and Postgres edges in 19.344 seconds.

## 2026-12-03: Phase 4 Gemini and MCP boundary

**Context:** Phase 4 needs image-to-graph parsing and one MCP server exposing the fixed pipeline. A provider response cannot be trusted as executable configuration input.

**Decision:** Use Google's `google-genai` Interactions API with structured JSON output and `store=false`; keep the API key in the server environment. Validate image type, size, and dimensions locally, then validate model output against the Pydantic graph schema and allow one corrective retry. Expose only the four specified MCP tools over stdio. Keep provider injection for offline tests.

**Evidence:** `src/sketchscaffold/images.py`, `llm.py`, `parser.py`, `render.py`, `diff.py`, and `server.py`, plus offline tests. Live provider and parse-to-wiring evidence remain outstanding because this workspace has no configured `GEMINI_API_KEY`.

## 2026-12-03: Gemini availability fallback

Use gemini-3.5-flash-lite once after the primary returns HTTP 500, 502, 503 or 504. The fallback receives the same image and structured response schema and remains subject to local Pydantic validation. Both models share the existing persistent 5-per-minute and 20-per-rolling-day quota. Do not fall back on 429, local quota exhaustion, authentication or invalid input errors. GEMINI_FALLBACK_MODEL may override the fallback; an empty value disables it. Removed the ignored temperature setting for these newer models. Offline suite: 69 passed.

## 2026-12-03: Phase 4 client evidence

Used Codex CLI and MCP Inspector as the two actual clients; the specification gives Claude Desktop/Codex as examples rather than mandating a particular pair. Claude Code returned a billing error, so it is not counted. Inspector's genuine UI screenshot and Codex's original JSONL tool records plus a clearly labeled archived-transcript screenshot are retained with hashes. This is not a second-client scope cut. Desktop capture was unavailable, and the Codex archive screenshot is explicitly not a native terminal screenshot.
