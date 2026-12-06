# Cached evaluation

Coverage: 20/20 sketches. Complete: true. No API calls or Docker execution.

| Metric | Result | Denominator |
|---|---|---|
| Nodes micro F1 | 72.5% | 20 cached sketches |
| Edges micro F1 | 47.1% | 20 cached sketches |
| Diff precision | 40.0% | 10/10 claims adjudicated |
| Compose wiring pass rate | 100.0% | 18 recorded local runs |
| Compose schema safety | 100.0% | 18 generated documents |

F1 covers recorded samples only. Missing samples are unmeasured. Invalid recorded parses receive zero true positives. No-claim diff precision is undefined. Synthetic fault-injection checks are excluded from these headline metrics.

A rejected model response is a measured parse failure, never an executed stack. Completeness measures coverage, not perfect accuracy. Claims are adjudicated against source images/ground truth; reviewer identities are recorded in review files.

| Subset | Sketches | Node F1 | Edge F1 |
|---|---|---|---|
| generated | 15 | 85.2% | 59.3% |
| mined | 5 | 46.2% | 24.5% |

| Sample | Parse model | Diff model | Node F1 | Edge F1 | Diff claims | Wiring |
|---|---|---|---|---|---|---|
| generated_01 | gemini/gemini-3.5-flash-lite | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 0 | True |
| generated_02 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 0 | True |
| generated_03 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 75.0% | 0 | True |
| generated_04 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 40.0% | 22.2% | 0 | True |
| generated_05 | nvidia/minimaxai/minimax-m3.1-flash | nvidia/minimaxai/minimax-m3.1-flash | 100.0% | 100.0% | 0 | True |
| generated_06 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 66.7% | 0 | True |
| generated_07 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | None/None | 0.0% | 0.0% | unmeasured | not run (rejected parse) |
| generated_08 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 66.7% | 2 | True |
| generated_09 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 0 | True |
| generated_10 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 80.0% | 0 | True |
| generated_11 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 88.9% | 2 | True |
| generated_12 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 40.0% | 0.0% | 0 | True |
| generated_13 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 0 | True |
| generated_14 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 100.0% | 0 | True |
| generated_15 | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 100.0% | 36.4% | 6 | True |
| mined_itwin_system_context | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 61.5% | 54.5% | 0 | True |
| mined_itwin_qa_workflow | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 70.6% | 31.6% | 0 | True |
| mined_kapil_file_ingestion | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | None/None | 0.0% | 0.0% | unmeasured | not run (rejected parse) |
| mined_router_mpp | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 0.0% | 0.0% | 0 | True |
| mined_teleprompter_architecture | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | nvidia/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 40.0% | 0.0% | 0 | True |

Missing samples: none
