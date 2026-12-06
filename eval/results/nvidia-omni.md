# Cached evaluation

Coverage: 1/20 sketches. Complete: false. No API calls or Docker execution.

| Metric | Result | Denominator |
|---|---|---|
| Nodes micro F1 | 100.0% | 1 cached sketches |
| Edges micro F1 | 100.0% | 1 cached sketches |
| Diff precision | 0.0% | 1/1 claims adjudicated |
| Compose wiring pass rate | 100.0% | 1 recorded local runs |
| Compose schema safety | 100.0% | 1 generated documents |

F1 covers recorded samples only. Missing samples are unmeasured. Invalid recorded parses receive zero true positives. No-claim diff precision is undefined. Synthetic fault-injection checks are excluded from these headline metrics.

A rejected model response is a measured parse failure, never an executed stack. Completeness measures coverage, not perfect accuracy. Claims are adjudicated against source images/ground truth; reviewer identities are recorded in review files.

| Subset | Sketches | Node F1 | Edge F1 |
|---|---|---|---|
| generated | 1 | 100.0% | 100.0% |

| Sample | Parse model | Diff model | Node F1 | Edge F1 | Diff claims | Wiring |
|---|---|---|---|---|---|---|
| generated_01 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 1 | True |

Missing samples: generated_02, generated_03, generated_04, generated_05, generated_06, generated_07, generated_08, generated_09, generated_10, generated_11, generated_12, generated_13, generated_14, generated_15, mined_itwin_system_context, mined_itwin_qa_workflow, mined_kapil_file_ingestion, mined_router_mpp, mined_teleprompter_architecture
