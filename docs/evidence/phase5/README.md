# Phase 5 evidence

**Complete, December 4, 2026.** [Full 20-sketch metrics](../../../eval/results/cached.md),
[completion/failure analysis](../../phase5-status.md), and
[local validation record](validation.json).

The current-prompt controlled example caught a missing database, reversed HTTP
arrow and missing database connection (3/3 claims). See
[its raw response](graph-context-glm/controlled-diff.json),
[adjudication](graph-context-glm/controlled-review.json),
[explicit correction](graph-context-glm/correction.json),
[regenerated graph](graph-context-glm/regenerated/rendered.png), and
[corrected wiring](graph-context-glm/corrected-wiring.json).
The original dense experiment below remains as failure evidence. A dense GLM
follow-up [timed out](graph-context-dense/failed-attempt.json); no quality score
was assigned to that missing response.

The images below are direct renderer outputs, not screenshots of a UI. No web UI
was added in this phase. Codex performed the implementation, offline verification,
and provisional claim adjudication; the exact coding-model identifier is not
exposed in this session. The live visual model was `gemini-3.5-flash-lite`.

## Natural parse sample

- [Original PNG](../../../eval/generated/images/generated_01.png)
- [Recorded Phase 4 parse](../../phase4-parsed.json) and
  [original local wiring](../../phase4-live-wiring.json)
- [Graphviz rendering](parsed-render.png)
- [Content-bound live diff cache and raw response](../../../eval/cached/generated_01.json)
- [Final headline metrics with 20/20 outcomes](../../../eval/results/cached.md)

## Controlled errors

- [Original PNG](../../../eval/generated/images/generated_03.png)
- [Expected graph](../../../eval/generated/ground_truth/generated_03.json)
- [Injected graph JSON](injected-graph.json) and [DOT](injected-graph.dot)
- [Faulty rendering](injected-render.png) and [corrected rendering](corrected-render.png)
- [Raw provider response and input hashes](controlled-diff.json)
- [Claim-by-claim review](controlled-review.json), pending independent human review
- [Separate controlled-test metrics](controlled-results.json)

The correction rendering uses the known intended graph to demonstrate regeneration.
It is not an autonomous model fix or a second live verification of a corrected graph.

Replay without API quota:

```powershell
python -m eval.run --check-report eval/results/cached.json
python -m eval.fault_injection
```

`python -m eval.fault_injection --live` explicitly requests a live experiment and
refuses to overwrite existing evidence. Archive the previous experiment before
using it for a new run. Human edits regenerate through `python -m
sketchscaffold.review`; see [the project README](../../../README.md).

Detailed completion evidence and failure analysis: [Phase 5 status](../../phase5-status.md).
