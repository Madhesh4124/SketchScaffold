# Gemini Flash Lite and MiniMax comparison

December 6, 2026. A matched parse-only diagnostic now covers the same seven
previously declared control/failure cases with both models. Gemini used
`gemini-3.5-flash-lite`, the previously working Gemini model. MiniMax used
`minimaxai/minimax-m3.1-flash` through NVIDIA. No default provider was changed.

| Metric | Gemini Flash Lite | MiniMax |
|---|---|---|
| Measured outcomes | 7/7 | 7/7 |
| Schema-valid parses | 7/7 | 6/7 |
| Node micro F1 | 75.9% | 94.7% |
| Edge micro F1 | 74.1% | 83.0% |
| Generated node F1 (5 cases) | 100.0% | 100.0% |
| Generated edge F1 (5 cases) | 93.0% | 95.2% |
| Mined node F1 (2 cases) | 0.0% | 76.9% |
| Mined edge F1 (2 cases) | 0.0% | 36.4% |

MiniMax performs better on this selected diagnostic. Gemini correctly handles
the long HTTP arrow in generated_04 that MiniMax reverses. Gemini replaces one
expected edge in generated_12 and adds an extra edge in generated_15. Its mined graphs
have no exact supported label/kind matches to the existing annotations. MiniMax
retains five of six annotated Kapil nodes, but still misses connections; its
Router MPP empty-graph schema rejection remains a measured failure.

The mined ground truths describe supported subgraphs of larger diagrams and
include service-kind projections that are not always explicit in the image.
Their scores must be read with that scope limitation. Zero label/kind matches
does not establish that every drawn object was visually misunderstood.

## Protocol and evidence

The [plan](../eval/comparisons/gemini-minimax/plan.json) was saved before new
Gemini calls. Five images are project-generated synthetic diagrams; two are
MIT-licensed public diagrams recorded in the mined manifest. All seven images
were checked against their committed Git blobs before transmission.

Gemini collected seven new parse outcomes, using nine requests including two
schema-correction attempts across different samples. It used a separate cache, explicit provider/model,
disabled fallback, and the existing shared 5/minute and 20/rolling-day cap.
MiniMax reuses its December 4 frozen outcomes for exactly the same cases, with
no new MiniMax calls or replacement of its rejected response. The replay checks
input/ground-truth hashes, initial prompt and schema hashes, provider/model,
and bounded correction attempts. Both cohorts use `parse-v2-verbatim-arrows`.

- [Machine-readable results](../eval/comparisons/gemini-minimax/results.json)
- [New Gemini raw evidence](../eval/cached/gemini-minimax/gemini/)
- [Frozen MiniMax evidence](../eval/cached/accuracy-v3/minimax/)
- [Offline replay](../eval/compare_providers.py): `python -m eval.compare_providers`

These seven selected known-failure/control cases are not a random holdout.
Runs occurred on different dates. This compares the named model versions,
not all Gemini and MiniMax offerings, and does not establish visual-diff quality,
latency, cost, or wiring correctness. The original full 20-sketch Phase 5 report
and the separate incomplete GLM experiment remain unchanged. No new Docker run
or automatic graph correction was performed.
