# Cached evaluation

Coverage: 2/20 sketches. Complete: false. No API calls or Docker execution.

| Metric | Result | Denominator |
|---|---|---|
| Nodes micro F1 | 100.0% | 2 cached sketches |
| Edges micro F1 | 100.0% | 2 cached sketches |
| Diff precision | unmeasured | 0/0 claims adjudicated |
| Compose wiring pass rate | unmeasured | 0 recorded local runs |
| Compose schema safety | 100.0% | 2 generated documents |

F1 covers recorded samples only. Missing samples are unmeasured. Invalid recorded parses receive zero true positives. No-claim diff precision is undefined. Synthetic fault-injection checks are excluded from these headline metrics.

A rejected model response is a measured parse failure, never an executed stack. Completeness measures coverage, not perfect accuracy. Claims are adjudicated against source images/ground truth; reviewer identities are recorded in review files.

| Subset | Sketches | Node F1 | Edge F1 |
|---|---|---|---|
| generated | 2 | 100.0% | 100.0% |

| Sample | Parse model | Diff model | Node F1 | Edge F1 | Diff claims | Wiring |
|---|---|---|---|---|---|---|
| generated_02 | nvidia/z-ai/glm-5.3-flash | nvidia/z-ai/glm-5.3-flash | 100.0% | 100.0% | 0 | None |
| generated_04 | nvidia/z-ai/glm-5.3-flash | None/None | 100.0% | 100.0% | unmeasured | None |

## Structured-claim audit

Raw precision: unmeasured across 0/0 adjudicated raw flags. Suppressed: 0; adjudicated real errors suppressed: 0.
Zero retained claims have undefined precision. Graph consistency does not prove that the source image was read correctly. Suppressed claims remain reviewable.

Missing samples: generated_01, generated_03, generated_05, generated_06, generated_07, generated_08, generated_09, generated_10, generated_11, generated_12, generated_13, generated_14, generated_15, mined_itwin_system_context, mined_itwin_qa_workflow, mined_kapil_file_ingestion, mined_router_mpp, mined_teleprompter_architecture
