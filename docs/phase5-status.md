# Phase 5: completed evaluation and round-trip verification

**Status: complete, December 4, 2026.** All 20 evaluation sketches have recorded
outcomes. Eighteen produced valid graphs, current-version visual diffs and local
wiring results; two failed schema validation after the bounded correction retry
and were never executed. Every asserted current diff claim is adjudicated.

Phase 5 completes the verification/evaluation deliverables. The measured parsing
and diff accuracy remain limited; this report does not certify architecture
correctness or production readiness.

## Completion criteria and evidence

| Criterion | Evidence |
|---|---|
| Render graphs and surface missed nodes/misread arrows | Graphviz DOT/PNG; [live controlled test](evidence/phase5/graph-context-glm/controlled-diff.json) caught a missing database, reversed HTTP arrow and missing database connection |
| Support correction and regeneration | [Explicit correction record](evidence/phase5/graph-context-glm/correction.json), [edited JSON](evidence/phase5/graph-context-glm/corrected-graph.json), [regenerated render](evidence/phase5/graph-context-glm/regenerated/rendered.png), validated Compose/config and [corrected wiring run](evidence/phase5/graph-context-glm/corrected-wiring.json) |
| Measure F1, diff precision, wiring and safety; document failures | [Full report](../eval/results/cached.md), [machine-readable results](../eval/results/cached.json), raw records in `eval/cached/`, and failure analysis below |
| Cached CI, no live quota in ordinary tests | [.github/workflows/ci.yml](../.github/workflows/ci.yml), strict cached replay, provider-injection tests, and [local validation record](evidence/phase5/validation.json) |

## Final measurements

| Metric | Result | Counts / denominator |
|---|---|---|
| Node micro F1 | **72.5%** | TP 58, FP 25, FN 19; all 20 sketches |
| Edge micro F1 | **47.1%** | TP 33, FP 40, FN 34; all 20 sketches |
| Round-trip diff precision | **40.0%** | 4 correct flags / 10 asserted flags, all adjudicated |
| Compose wiring pass rate | **100%** | 18/18 accepted graphs; rejected parses did not run |
| Compose schema safety | **100%** | 18/18 generated documents validated; zero unsafe outputs |
| Graph acceptance | **90%** | 18 valid graphs / 20 inputs; 2 bounded-retry rejections |

| Subset | Sketches | Node F1 | Edge F1 |
|---|---|---|---|
| Generated | 15 | 85.2% | 59.3% |
| Mined | 5 | 46.2% | 24.5% |

F1 uses one-to-one, case/punctuation-normalized label and exact kind matching;
parser-local IDs do not define identity. A trailing printed kind token is
ignored. Edges require matching endpoints, direction and type. Repeated labels
prefer equal IDs, then sorted IDs. There is no fuzzy or topology-based score
optimization. Both rejected parses contribute false negatives to headline F1.

The mined ground truths annotate supported subgraphs of larger scenes, and some
kinds/edge types are human projections rather than visible image labels. Exact
matching also penalizes caption differences such as `AI Agent (client)` versus
`Agent client`. Mined results therefore combine parser errors with annotation
scope and representation differences. Source scenes, licenses and annotations
were retained; the benchmark was not relabeled to improve the numbers.

Models were selected based on availability, not by scoring several responses
and choosing the best. The report identifies every actual parse/diff model and
includes per-parse-model aggregates. Heterogeneous subsets are not a controlled
head-to-head model benchmark. The separate one-sample Omni repeat and synthetic
fault tests are excluded from headline metrics.

## Findings and fixes

1. **Confusion about the rendered graph.** Earlier diffs claimed present edges
   were missing or correctly directed arrows were reversed. The revised
   `visual-v2-graph-context` prompt supplies the canonical parsed JSON alongside
   both images. It instructs the model to establish original arrowheads and
   verify the graph before asserting a difference. All 18 current diff reports
   use this version. Earlier reports/reviews/renders are archived as
   `*.diff-*.json`, `*.diff-*.rendered.png` and associated review files.
2. **Schema-rejected outputs.** `generated_07` repeatedly used an `http-call`
   edge to Redis. `mined_kapil_file_ingestion` mapped unsupported S3/SQS services
   to allowed kinds and retained a dependency originating at Redis. Both failed
   the graph schema after two responses. Raw attempts are preserved; neither
   produced Compose or reached Docker. Correction feedback now includes the
   bounded validation reason, not only a field location. Historical failures
   remain counted; no live improvement is claimed for that feedback change.
3. **Labels, omitted edges and scope errors.** Samples 04 and 12 lost numeric
   label suffixes; several dense graphs omitted or misrouted typed edges. The
   matcher remains strict, and these errors remain in F1. Mined diagrams often
   produced extra services outside the annotated subgraph.
4. **Phantom and missed diff claims remain.** Samples 08 and 11 made false
   direction claims. Sample 15 flagged six parsed arrows; four were actual
   endpoint/type/extra-edge errors and two were correct edges. Some other
   erroneous parses received no asserted differences. Lower claim volume is
   not proof of improved recall or correctness.
5. **Transient service failures.** NVIDIA transport timeouts interrupted
   collection and some optional follow-ups. Completed stages were retained;
   only missing stages were resumed, and all attempts stayed within the
   independent provider budgets. A dense GLM follow-up timed out and has
   [no assigned quality score](evidence/phase5/graph-context-dense/failed-attempt.json).
6. **Operational/cache fixes.** The collector can pace local minute limits
   without bypassing daily caps or HTTP 429. Windows replacement retries handle
   brief file locks. Ground-truth hashes use canonical JSON across CRLF/LF
   checkouts. Refreshing a diff archives prior evidence without reparsing a
   rejected sample or changing a recorded parse/wiring outcome.

## Diff adjudication and controlled verification

The 10 current flags were checked by Codex against original PNGs, parsed graphs
and programmatic ground truth. Reviewer identities, exact claim text, report
hashes and evidence notes are stored in each `.review.json`. These are explicit
ground-truth adjudications; independent human review is not claimed.

Bare typed edges in `misread_arrows` flag that parsed edge for review and count
as correct only if it is a real mismatch. Explicit correction directions/types
must themselves agree with the source. Uncertainty and summaries do not enter
precision. No-claim precision is undefined, never 100%.

The original dense Flash Lite experiment remains at **2/4** correct claims with
a missed reversal. A separate current-prompt GLM experiment on `generated_02`
correctly surfaced **3/3** flags: missing Primary Store, reversed Web API ->
Worker API 2 HTTP arrow, and missing Worker API 2 -> Primary Store connection.
The corrected graph was explicitly edited, regenerated with zero API calls,
matched ground truth, and passed local wiring in **10.844 seconds** with teardown.
This demonstrates the correction path; it is not an autonomous correction loop
or evidence of universally accurate diffing. The different model/source means
the controlled scores are not a causal prompt-only comparison.

## Verification

**153 offline tests passed.** Ruff lint/format, compileall, secret-value checks,
documentation links, whitespace checks and all cached replay commands passed.
The exact command results are recorded in
[validation.json](evidence/phase5/validation.json).

```powershell
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
python -m eval.run --require-complete --require-diff-version visual-v2-graph-context --require-wiring-pass --check-report eval/results/cached.json
python -m eval.run --cache-dir eval/cached/nvidia-omni --output .sketchscaffold/omni-check.json --check-report eval/results/nvidia-omni.json
python -m eval.fault_injection
python -m eval.fault_injection --directory docs/evidence/phase5/graph-context-glm
```

Cached replay was verified with both API keys removed and Graphviz unavailable.
Ordinary render tests require Graphviz, but no API key or running Docker daemon.
CI runs strict coverage/current-diff/wiring checks against cached results and
both controlled replays. Local execution of these CI checks is recorded; a
remote GitHub Actions run is not claimed. Remote publishing/CI run evidence and
the hosted demo belong to the release work in Phase 6.
