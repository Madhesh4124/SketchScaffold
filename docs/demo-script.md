# Demo recording script

Use the public project-generated sketches only. Do not show `.env`, the Secret
Manager value view, account/billing details, or other desktop windows.

1. Open the [live demo](https://sketchscaffold-407023111120.asia-south1.run.app).
   Explain that the input is a PNG or photo; Excalidraw JSON is evaluation-only.
2. Open a saved example and inspect its graph, original, Compose and visual diff.
   Point out its recorded model attribution and zero model calls.
3. Show the Gemini/MiniMax selector. A choice applies to the next live parse or
   comparison; opening an example never rewrites its historical attribution.
4. For a genuine live segment, upload `eval/generated/images/generated_03.png`,
   select MiniMax and parse. Each operation/correction consumes the shared cap.
   Review the output and use the separate visual comparison button once.
5. Inspect the claims against the original; uncertainty/no claims do not prove
   correctness. Show discarded claims if present. Edit JSON only for a correction
   supported by the source, then regenerate without another model call.
6. Download Compose. The hosted demo previews it; it does not execute the stack.
7. In a local terminal, use the reviewed graph with the existing Docker shim and
   show the actual wiring result and teardown. The recorded current check is in
   `docs/evidence/phase6/local-wiring.json`, and covers all three edge kinds.
8. Explain the limitation: passing connectivity does not prove the architecture
   sketch was parsed correctly. Close with the honest full 20-sketch benchmark.

Keep the full local-run segment authentic. Replaying a cached response must be
labeled cached; displaying an old wiring report is not a newly executed check.
Retain the original recording and link it in the evidence pack before marking
the recorded-demo criterion complete.
