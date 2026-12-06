# NVIDIA integration verification

December 4, 2026. This document preserves the **initial integration checkpoint**.
Phase 5 has since completed all 20 measured outcomes; see the
[final Phase 5 report](phase5-status.md). Adding models did not eliminate accuracy
failures. Counts and results below describe the initial checkpoint, not the final run.

## Capabilities and source checks

- [MiniMax M3.1 Flash](https://docs.api.nvidia.com/nim/reference/minimaxai-minimax-m3-1-flash)
  and [GLM 5.3 Flash](https://docs.api.nvidia.com/nim/reference/z-ai-glm-5-3-flash)
  accept image inputs. Both returned schema-valid graph JSON through the hosted
  chat-completions endpoint in one-request live smoke tests.
- [Nemotron Lightning](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/modelcard)
  is text-only. Its text graph smoke test passed, but the image pipeline rejects
  it before quota reservation or transmission. It cannot verify a sketch.
- [Nano Omni](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/build)
  accepts images and returns text. Its hosted endpoint lists structured output as
  unsupported. The client omits `response_format`, asks for JSON, disables
  reasoning output, and relies on the same local Pydantic validation and bounded
  correction retry. PNG and JPEG are allowed; unsupported formats fail locally.
- NVIDIA's [trial FAQ](https://forums.developer.nvidia.com/t/nvidia-nim-faq/300317)
  says rate limits vary by model/account/load. The 10/minute and 100/rolling-day
  NVIDIA limits are application budgets, not verified account entitlements.
  The API trial terms linked from the
  [model card](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-nano-omni-30b-a3b-reasoning)
  govern hosted service use; this integration does not assert zero data retention.

## Routing and quota

`VLM_PROVIDER=auto` lazily tries Gemini, then NVIDIA for missing Gemini
configuration, local Gemini exhaustion, or final transient 5xx. Upstream invalid
request, authentication, and 429 errors stop without fallback. NVIDIA tries at
most its selected model plus one configured, image-compatible fallback on
transient 5xx/transport failures. Invalid model output is handled by the existing
one-correction parser/diff retry, not by shopping across models for a nicer answer.

The NVIDIA adapter reserves every attempted transmission in a separate shared
SQLite ledger. The Gemini 5/minute, 20/rolling-day cap is unchanged. Evaluation
supports at most two concurrent samples, each with its own client; each batch
settles before another starts. Cached replay uses neither adapter nor Docker.

## Live evidence

All input images were public project-generated sketches. Ten NVIDIA requests
were reserved in this session: three initial model smoke tests, one initial Omni
smoke test, two Omni pipeline requests, and four requests for two MiniMax samples.
No key, authorization header, or private diagram is included in the evidence.

| Check | Result | Evidence |
|---|---|---|
| MiniMax image -> graph JSON | Passed | [Raw response](evidence/nvidia/minimaxai--minimax-m3.1-flash.json) |
| GLM image -> graph JSON | Passed | [Raw response](evidence/nvidia/z-ai--glm-5.3-flash.json) |
| Lightning text -> graph JSON | Passed, text only | [Raw response](evidence/nvidia/nvidia--nemotron-3.5-lightning-30b-a3b.json) |
| First Omni smoke test | Rejected invalid space-containing node IDs | [Original failure](evidence/nvidia/nvidia--nemotron-3-nano-omni-30b-a3b-reasoning.json) |
| Omni pipeline after explicit ID instructions | Valid 2-node/1-edge graph; visual diff produced a phantom reversal claim | [Recorded parse/diff](../eval/cached/nvidia-omni/generated_01.json) |
| Omni Redis wiring | Passed in 7.36s, teardown completed | Same record's wiring report |
| MiniMax parallel sample collection | Two parse/diff pairs completed | [Sample 2](../eval/cached/generated_02.json), [sample 3](../eval/cached/generated_03.json) |
| MiniMax local wiring | Passed in 7.953s and 9.406s, teardown completed | Same records' wiring reports |

Docker Desktop was initially stopped. Failed wiring reports are preserved as
`*.wiring-*.json` beside the Omni cache. Starting Docker Desktop in the host
session allowed the final checks to pass. `--wiring --retry-wiring` archives the
previous report and reuses model outputs, spending no API quota.

## Quality findings

At this checkpoint, the main evaluation covered **3/20** unique
sketches: one original Gemini sample plus two MiniMax samples. Micro node F1 is
1.0 and edge F1 is 0.8571. Wiring and schema safety are each 3/3. The report
identifies each parse/diff model and provides per-parse-model aggregates.
These different subsets are not a head-to-head model benchmark.

On generated_03, MiniMax preserved all nodes and three of five edges. It omitted
Web API -> Session Cache (`db-connection`) and Worker API 3 -> Session Cache
(`tcp-dep`). Its diff made four incorrect claims, including claiming that an edge
already present was missing, and claiming that a correctly directed HTTP edge was
reversed. Earlier reports and claim reviews are archived in
[the cache directory](../eval/cached/); the active report now uses the revised prompt.

Omni's [separate report](../eval/results/nvidia-omni.md) repeats generated_01:
node/edge F1 1.0, but its diff's sole reversal claim was false (precision 0/1).
[Provisional review](../eval/cached/nvidia-omni/generated_01.review.json).
Both reviews were performed by Codex against the original images and known
ground truth; independent human review remains pending. No automatic graph edits
were made, and no unverified quality improvement is claimed.

## Local validation

148 offline tests pass, including image capability rejection, image-byte
preservation, fallback eligibility, schema enforcement boundaries, truncated
responses, credential/body sanitization, independent quotas, concurrent quota
reservation, and Windows cache-write recovery. Lint and formatting pass.
Remote CI evidence remains pending.
