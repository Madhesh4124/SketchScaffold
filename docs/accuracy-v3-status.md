# Accuracy iteration: implemented, live comparison incomplete

December 4, 2026. Parser/diff improvements are implemented. The separate frozen
comparison completed **7/7 MiniMax outcomes** and **2/7 GLM parses**. GLM diff
and subsequent parse requests timed out; five planned GLM cases remain unmeasured.
The original 20-sketch Phase 5 cache and report remain unchanged.

## Parsing

- `parse-v2-verbatim-arrows` explicitly preserves numeric suffixes/indices and
  visible label text; it traces tails through bends/crossings to arrowheads.
- Explicit supported edge-type labels win. An otherwise clear FastAPI ->
  Redis/Postgres dependency defaults to `db-connection`; explicit raw TCP or
  healthcheck dependencies use `tcp-dep`. HTTP never targets a database.
- Clearly unsupported object stores, queues, users, SaaS, hardware and wallets
  are omitted rather than projected into FastAPI/Redis/Postgres. Incident edges
  are omitted too. The Pydantic allowlist remains the execution boundary.
- Parsing remains one request with at most one invalid-schema correction retry.
  A two-stage parser was deferred so this iteration can measure prompt/model
  changes without doubling every parse request.
- Node/edge scoring and all ground truths are unchanged. Generated and mined
  results remain separate; prompt rules do not encode mined annotation IDs.

## Structured diff and graph consistency

`visual-v3-structured-checked` replaces free-text live claims with versioned
node and arrow objects. Node claims specify id/label/kind/evidence. Arrow claims
specify endpoint ids/labels, edge type, issue (`missing`, `reversed`, `wrong_type`
or `extra`), observed type where relevant, and visual evidence.

The Python filter sends **zero additional VLM requests**. It suppresses:

- missing nodes/edges already present in the canonical graph;
- extra nodes/edges absent from that graph;
- reversals without an opposite graph edge, or where the expected edge already exists;
- wrong-type claims without a different observed graph type;
- unknown/ambiguous identities, mismatched id/label pairs and unsupported edge semantics.

Missing original-only endpoints must be backed by a reported missing node. Known
duplicate labels require canonical IDs. Structured claims are never applied to
the graph automatically. Suppression cannot prove a source interpretation false:
an unresolved identity can hide a real error. Each suppressed claim retains its
original payload, category, index and reason in `discarded_claims`.

The actionable summary is computed from retained counts. `model_summary` keeps
the original, unverified prose for audit. Raw and retained claim precision are
reported separately, including any adjudicated real flags suppressed. Review
templates include both retained and discarded claims. An all-filtered/no-claim
report has undefined precision and cannot be called 100% accurate.

Legacy reports remain readable for cached evaluation, but a live legacy response
cannot bypass the new structured validation/filter. The MCP tool names remain
unchanged; new results carry `schema_version="structured-v1"`.

## Rendering and model routing

Graphs display stable node IDs alongside labels and use polylines. Left-to-right
layout remains a rendering convention, not an assertion that it matches the
original drawing. Orthogonal routing was not adopted because Graphviz documents
limitations with edge labels in `dot` ([Graphviz reference](https://graphviz.org/docs/attrs/splines/)).

Parse and diff models can be configured independently:

```dotenv
VLM_PARSE_PROVIDER=nvidia
VLM_PARSE_MODEL=minimaxai/minimax-m3.1-flash
VLM_DIFF_PROVIDER=nvidia
VLM_DIFF_MODEL=z-ai/glm-5.3-flash
```

This is an explicit GLM configuration example, not the default or a measured
recommendation. Without task overrides, the NVIDIA diff route uses
`NVIDIA_DIFF_MODEL`, then `NVIDIA_MODEL`, then MiniMax. Explicit model arguments
win. GLM was not promoted after the observed timeouts. Comparison runs use
`--no-fallback` to prevent model mixing.

## Frozen comparison and results

[The plan](../eval/comparisons/accuracy-v3/plan.json) was saved before new calls.
It selects a simple control plus six known label/edge/schema failures:
generated_02, generated_04, generated_07, generated_12, generated_15,
mined_router_mpp and mined_kapil_file_ingestion. Both proposed cohorts use the
same new prompts/render/schema, separate caches and disabled fallback.
Prompt-prefix hashes in the plan use canonical JSON-string hashing; attempt
records hash the full UTF-8 prompt, including canonical graph context.

| Seven selected cases | Original baseline, same cases | New MiniMax |
|---|---|---|
| Node micro F1 | 46.2% | 94.7% |
| Edge micro F1 | 20.8% | 83.0% |
| Schema-valid parses | 5/7 | 6/7 |

| Source subset | Cases | MiniMax node F1 | MiniMax edge F1 |
|---|---|---|---|
| Generated | 5 | 100.0% | 95.2% |
| Mined | 2 | 76.9% | 36.4% |

Sample 04 preserves all numeric labels but still reverses the long HTTP arrow
(edge F1 80%); its diff misses that error. Samples 07 and 12 now match truth,
including the previous schema rejection and suffix failures. The Router MPP
parse returns an empty graph twice and is retained as a schema failure. Its
source mostly depicts unsupported client/Hono/hardware/wallet components;
the annotated FastAPI projection remains a scope mismatch. Kapil retains five
of six supported nodes but misses Content Router and bypasses it with wrong
edges. Unsupported S3/SQS/OpenSearch are excluded from parsed output.

MiniMax produced nine raw diff flags, all on Kapil. Codex adjudicated them
against the source, ground truth and canonical graph: **1/9 raw precision
(11.1%)**, **1/5 retained precision (20.0%)**. Four contradictory missing-edge
claims were suppressed because their typed edges already exist; none of those
four was judged a real error. The retained true claim is Content Router. The
four retained false claims project unsupported services or connections into
the supported schema. This exposes a remaining model/scope limitation; graph
consistency alone cannot remove it. The other five valid diffs have no claims,
with undefined precision. Independent human adjudication is not claimed.

GLM's two measured cases (02 and 04) have 100% node/edge F1, versus 62.5%/46.2%
for those same two historical cases. Only sample 02 has a completed new diff,
with zero claims and undefined precision. Sample 04's diff, a separate seeded
structured-diff check, and the next parse-only case timed out. Those failures
have no invented quality scores. Five GLM cases remain pending, so this is not
a completed seven-case model ranking. The earlier v2 GLM 3/3 seeded result
does not validate the new structured prompt.

On the two cases measured by both new cohorts, MiniMax has 100% node / 85.7%
edge F1 and GLM has 100% / 100%. Only seven expected edges are involved; this
overlap is reported explicitly rather than comparing a seven-case aggregate
directly with a two-case aggregate.

The initial MiniMax HTTP 429 stopped collection. After a cooldown, an explicit
same-model retry succeeded and the remaining MiniMax cases were collected with
30-second batch pacing. No cap was increased, automatic 429 retry added, or
model substituted. GLM collection stopped after the subsequent transport failures.

This diagnostic selection is not a random holdout. Historical and new runs
change prompts and often models together, so they do not isolate either cause.
No improved full-20 accuracy, wiring rate, or general diff precision is claimed.

- [Comparison results](../eval/comparisons/accuracy-v3/results.json)
- [MiniMax cache/evidence](../eval/cached/accuracy-v3/minimax/)
- [Initial rate-limit record](../eval/cached/accuracy-v3/minimax/collection-error-first-429.json)
- [GLM transport failure](../eval/cached/accuracy-v3/glm/collection-error.json)
- [Structured controlled-check failure](evidence/accuracy-v3/structured-control/failed-attempt.json)
- [MiniMax cached report](../eval/comparisons/accuracy-v3/minimax.md)
- [GLM partial cached report](../eval/comparisons/accuracy-v3/glm.md)

If resuming GLM later, select only the five pending IDs in `results.json`, with
the same model, `--no-fallback` and GLM cache directory. `--parse-only` permits
graph collection without diff or Docker. Collect the missing sample 04 diff
separately. Do not rerun the rejected MiniMax case to replace its recorded
failure, substitute fallback responses, drop pending samples, or overwrite the
Phase 5 baseline to improve the reported result.

## Offline verification

The original Phase 5 report still replays exactly with its pinned
`visual-v2-graph-context` prompt version. CI now pins that frozen version rather
than requiring the latest live schema, and also replays this diagnostic without
provider access. Existing cached render versions are accepted only from the
explicit renderer-version allowlist and still require matching PNG hashes.

Tests cover contradictory and valid claims, ambiguous labels, missing-node
endpoints, wrong types, raw/retained denominators, no graph mutation, role-specific
selection and disabled comparison fallback. Validation results are recorded in
[accuracy-v3 validation](../eval/comparisons/accuracy-v3/validation.json).
All 174 offline tests, lint, formatting, compilation, original baseline replay,
legacy controlled replays and the cached diagnostic replay pass locally.
No remote CI execution is claimed.
