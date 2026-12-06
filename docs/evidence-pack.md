# Evidence Pack

## Current Phase 6 demo — deployed, December 6, 2026

[Live workbench](https://sketchscaffold-407023111120.asia-south1.run.app) includes
Gemini/MiniMax selection, upload, graph/Compose preview, visual diff, JSON
correction, download, and four zero-call examples. Both hosted model choices
were exercised successfully. A fresh hosted parse also passed local HTTP/TCP/DB
wiring with teardown. 199 offline tests pass after the [review fixes](review-e135575.md), and [GitHub CI passed](https://github.com/Madhesh4124/SketchScaffold/actions/runs/47614649588). Durable caps, Secret Manager and
an INR 100 budget excluding credits are configured. [Status and evidence](phase6-status.md).
Recorded video, review evidence and final release/submission checks remain open;
the live demo alone does not close the entire Phase 6 checklist.

## Gemini and MiniMax check — December 6, 2026

The requested matched seven-case parse diagnostic is complete. Gemini Flash Lite
scores 75.9% node / 74.1% edge F1; frozen MiniMax scores 94.7% / 83.0%.
The original Phase 5 benchmark remains unchanged. Protocol, raw evidence,
subset limitations and cached replay: [comparison report](gemini-minimax-status.md).
Graphviz was restored in ignored workspace tools; all 174 offline tests pass.

Track the project evidence for the eight challenge lifecycle stages. Add links to Codex sessions, pull requests, CI runs, screenshots, evaluation reports, and releases as they become available. Record the model and Codex capability used for each item.

| Stage | Evidence to collect | Status |
|---|---|---|
| Understand | Excalidraw format, VLM failure modes, Docker threat notes, license audit | Source understanding linked below; original session/screenshot provenance is not claimed |
| Plan | Approved specification, phase plan, architecture diagram | Specification available locally |
| Build | Implementation pull requests and commit history | Phase 2 and Phase 3 pushed to `main`; Phase 3 commit `122c62a` |
| Test | Unit test output, cached evaluation report, wiring checks | Phase 5: 153 tests passed, full 20-sketch evaluation; 18 valid wiring runs and 2 safely rejected parses. Final evidence linked below |
| Review | Review findings and fixes | User-supplied review of `e135575` reproduced and fixed; [findings and validation](review-e135575.md). PR review/screenshot still pending |
| Document | README, AGENTS.md, DECISIONS.md, recorded demo | Core docs and Phase 5 evidence current; recorded video pending Phase 6 |
| Ship | Public release and live demo URL | [Live demo](https://sketchscaffold-407023111120.asia-south1.run.app) deployed; tagged release and final public/incognito checklist pending |
| Automate | CI workflow and run history, skill or scheduled task evidence | Cached [GitHub CI passed](https://github.com/Madhesh4124/SketchScaffold/actions/runs/47612712922); automatic deploy identity and skill/task evidence pending |

### Understand: source records

- [Excalidraw binding/graph extraction](../eval/excalidraw_utils.py),
  [mined-scene audit](../eval/audit_mined.py),
  [source/license manifest](../eval/mined/manifest.json), and preserved licenses.
- [Parser and visual-diff failure analysis](phase5-status.md) and the
  [separate accuracy iteration](accuracy-v3-status.md).
- [Compose allowlist](../src/sketchscaffold/compose_models.py),
  [restricted Docker shim](../src/sketchscaffold/docker_shim.py), and
  [security decisions](../DECISIONS.md).

These are inspectable project records, not substitutes for an original Codex
session or screenshot if the challenge requires that particular evidence format.

### Phase 4 (in progress)

- Implementation: local parser, Gemini adapter, renderer/diff, and stdio MCP server with four tools added; not pushed.
- Offline verification: Ruff check/format, compileall, and diff whitespace checks passed; `.venv\Scripts\python -m pytest -q` passed (56 tests). MCP tool registration is covered by an in-process registry check.
- Packaging: editable install/console-entry verification was attempted, but pip could not resolve PyPI to fetch Hatchling in this restricted network.
- Outstanding: live parse-to-wiring run requires server-side `GEMINI_API_KEY`; independent MCP client connection evidence is not recorded.

### Live Gemini attempt — 2026-12-03

Python stdio MCP initialization/list-tools succeeded. Gemini 3.8 Flash parse requests returned HTTP 503 Service Unavailable. The full parse-to-wiring run and second independent client remain outstanding. Local quota ledger records nine conservative reservations; 5 RPM / 20 per rolling 24 hours are enforced and SDK retries disabled. Offline suite: 58 passed.

### Phase 4 continuation — 2026-12-03

- Retried live parsing through a Python stdio MCP client. Initialization and all four tool registrations succeeded. Gemini returned HTTP 503 on both attempts; no graph, Compose, or wiring result was produced by this live pipeline.
- Found that the installed Google SDK normalizes attempts=0 to 1. Corrected quota enforcement to reserve at the HTTP request hook, covering each automatic retry before transmission. Previous claims that retries were disabled are superseded by this finding.
- Ledger holds 11 conservative attempts in the last rolling day at this check. At most 9 remain locally; shared-key use outside this application is unknown.
- Added docs/mcp-clients.example.json for client configuration without embedding credentials. Actual Codex and Claude client tool-call screenshots remain outstanding.
- Offline validation after quota fix: 58 tests passed. Phase 4 remains in progress due to live provider 503 responses and missing actual client screenshot evidence.

Final Phase 4 local check: editable install succeeded; 59 tests, Ruff check/format, compileall and whitespace checks passed. Real known-graph MCP Redis wiring passed in 9.547 seconds with teardown. Live Gemini parsing remains blocked by 503; actual client screenshot evidence is outstanding. These limitations are also recorded in docs/phase4-status.md.

Fallback verification: Gemini 3.8 Flash returned 503; Gemini 3.5 Flash Lite returned 200. Full live parse-to-MCP-Compose-to-Redis-wiring passed in 7.437 seconds with teardown. Evidence: docs/phase4-parsed.json and docs/phase4-live-wiring.json. 69 offline tests passed. Quota ledger: 16/20. Actual two-client screenshots remain outstanding.

## Current Phase 4 status — complete, December 3, 2026

This status supersedes earlier in-progress entries. Functional pipeline, live Flash Lite parse-to-wiring run, and two actual MCP client calls are verified. Clients: Codex CLI and MCP Inspector v2.13.0. Evidence and screenshot provenance: docs/evidence/phase4/README.md; status: docs/phase4-status.md. Native Inspector screenshot and labeled Codex transcript screenshot accompany raw records and hashes. Claude Code failed before tool execution due to billing and is not counted. No Gemini quota was used for client checks. Previous offline suite: 69 passed. Phase 5 evaluation and Phase 6 demo/release remain pending.

MCP logging follow-up: logging capability is now advertised, logging/setLevel controls per-client thresholds, and tool lifecycle events stream to clients. 73 tests passed and real Inspector Logs tab showed generate_compose start/completion. Evidence: docs/evidence/mcp-logging.json and docs/evidence/mcp-logging.png. No Gemini calls used.

## Phase 5 — in progress, December 4, 2026

- Build: Graphviz graph rendering, JSON correction/regeneration, cached/live
  evaluation commands, stale-evidence checks, and CI baseline replay added.
- Test: [initial metrics](../eval/results/cached.md) cover 1/20 natural samples;
  [controlled experiment](evidence/phase5/controlled-results.json) records 2/4
  correct diff claims and a missed reversed HTTP arrow. Raw responses and rendered
  visual evidence are linked in [the evidence index](evidence/phase5/README.md).
- Document: [Phase 5 status and failure analysis](phase5-status.md), README, and
  DECISIONS updated. Independent human claim review and remaining 19 natural
  samples are pending; Phase 5 is not complete.
- Automate: CI replays real cached outputs and compares committed metrics without
  VLM credentials or Docker. Actual CI run evidence remains pending.
- Models/capabilities: Codex file editing, terminal, offline tests, and visual
  inspection; exact coding-model identifier unavailable. Visual diff provider:
  `gemini-3.5-flash-lite`. Two successful live calls consumed the remaining local
  rolling budget, reaching 20/20; no cap was increased.
- Final local verification: 112 tests passed; lint, formatting, compile, cached
  baseline replay, controlled replay, documentation links, and whitespace checks
  passed. Strict completeness fails as expected with 19 samples unmeasured.

### NVIDIA continuation — December 4, 2026

[NVIDIA verification](nvidia-status.md) records live MiniMax/GLM image capability,
text-only Lightning, and Nano Omni's initial invalid IDs followed by a valid
parse/diff/local-wiring pipeline after explicit ID instructions. Two additional
MiniMax samples were collected concurrently. Main coverage is 3/20, node F1 1.0,
edge F1 0.8571, wiring and schema safety 3/3. Four MiniMax diff claims and one
separate Omni claim were provisionally judged false; independent review remains
pending. 148 offline tests pass. Ten NVIDIA requests were reserved under its new
independent local budget; Gemini's cap is unchanged. Phase 5 remains in progress.

## Current Phase 5 status — complete, December 4, 2026

This entry supersedes earlier in-progress Phase 5 statuses. All 20 sketches have
recorded outcomes, including two preserved schema rejections that contribute
false negatives to F1 and never reached Docker. Eighteen accepted graphs have
current-prompt diffs, fully adjudicated claims, safe Compose and passing local
wiring. Node F1 72.5%, edge F1 47.1%, diff precision 40% (4/10), wiring and schema
safety 18/18. This completes evaluation, not model accuracy improvement to a
production standard.

- Test: [Final metrics](../eval/results/cached.md),
  [machine-readable report](../eval/results/cached.json),
  [controlled GLM test](evidence/phase5/graph-context-glm/controlled-results.json)
  and [validation record](evidence/phase5/validation.json). 153 offline tests pass.
- Build: Canonical graph context in single-pass diff, bounded pacing, preserved
  failure coverage and archived refresh evidence. No autonomous correction loop.
- Document: [Completion and failure analysis](phase5-status.md). Codex performed
  evidence-based claim adjudication; independent human review is not claimed.
  Explicit correction/regeneration and corrected local wiring are recorded.
- Automate: CI requires full cached outcome coverage, current diffs, passing
  recorded wiring, and stable reports. Cached and controlled replays were run
  locally with keys removed. No remote GitHub Actions run is claimed.
- Models/capabilities: Original Gemini parse, NVIDIA MiniMax/Nano Omni collection,
  GLM controlled verification; actual models appear in raw records. Codex used
  terminal tools, file editing, visual inspection, unit tests and cached replay.
  Exact coding-model identifier is not exposed. No API cap was increased.

## Accuracy improvement iteration — December 4, 2026

Parser rules, versioned structured diff claims, deterministic graph checks,
audited suppressed claims, ID/polyline rendering and independent model routing
are implemented. The frozen seven-case MiniMax diagnostic yields 94.7% node /
83.0% edge F1 versus historical 46.2% / 20.8% on the same selected cases.
Generated-only edge F1 is 95.2%; mined-only is 36.4%. This is a failure-focused
diagnostic, not a random holdout or replacement for the 20-case Phase 5 report.

Four contradictory diff flags were removed: raw precision 1/9, retained 1/5,
zero adjudicated true flags suppressed. Retained unsupported-service claims
and a missed reversal remain. Codex adjudicated the claims; independent human
review is not claimed. GLM completed two parses, then diff, seeded-check and
parse-only requests timed out; five cases are pending and no default promotion
or completed model ranking is claimed. An initial MiniMax 429 stopped collection;
a later explicit same-model retry succeeded after cooldown. Quotas are unchanged.

- [Implementation and limitations](accuracy-v3-status.md)
- [Frozen plan](../eval/comparisons/accuracy-v3/plan.json),
  [cached comparison](../eval/comparisons/accuracy-v3/results.json),
  [validation](../eval/comparisons/accuracy-v3/validation.json)
- Verification: 174 offline tests, lint, formatting, compilation, frozen baseline
  equality, both legacy controlled replays and cached comparison pass locally.
  No provider calls or Docker execution in cached CI; no remote CI run claimed.
