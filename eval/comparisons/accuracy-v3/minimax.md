# Cached evaluation

Coverage: 7/20 sketches. Complete: false. No API calls or Docker execution.

| Metric | Result | Denominator |
|---|---|---|
| Nodes micro F1 | 94.7% | 7 cached sketches |
| Edges micro F1 | 83.0% | 7 cached sketches |
| Diff precision | 20.0% | 5/5 claims adjudicated |
| Compose wiring pass rate | unmeasured | 0 recorded local runs |
| Compose schema safety | 100.0% | 6 generated documents |

F1 covers recorded samples only. Missing samples are unmeasured. Invalid recorded parses receive zero true positives. No-claim diff precision is undefined. Synthetic fault-injection checks are excluded from these headline metrics.

A rejected model response is a measured parse failure, never an executed stack. Completeness measures coverage, not perfect accuracy. Claims are adjudicated against source images/ground truth; reviewer identities are recorded in review files.

| Subset | Sketches | Node F1 | Edge F1 |
|---|---|---|---|
| generated | 5 | 100.0% | 95.2% |
| mined | 2 | 76.9% | 36.4% |

| Sample | Parse model | Diff model | Node F1 | Edge F1 | Diff claims | Wiring |
|---|---|---|---|---|---|---|
| generated_02 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 100.0% | 0 | None |
| generated_04 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 80.0% | 0 | None |
| generated_07 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 100.0% | 0 | None |
| generated_12 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 100.0% | 0 | None |
| generated_15 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 100.0% | 0 | None |
| mined_kapil_file_ingestion | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 90.9% | 44.4% | 5 | None |
| mined_router_mpp | nvidia/minimaxai/minimax-m3.1-flash | None/None | 0.0% | 0.0% | unmeasured | not run (rejected parse) |

## Structured-claim audit

Raw precision: 11.1% across 9/9 adjudicated raw flags. Suppressed: 4; adjudicated real errors suppressed: 0.
Zero retained claims have undefined precision. Graph consistency does not prove that the source image was read correctly. Suppressed claims remain reviewable.

Missing samples: generated_01, generated_03, generated_05, generated_06, generated_08, generated_09, generated_10, generated_11, generated_13, generated_14, mined_itwin_system_context, mined_itwin_qa_workflow, mined_teleprompter_architecture
