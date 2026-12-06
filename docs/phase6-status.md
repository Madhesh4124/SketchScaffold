# Phase 6: web demo and release readiness

December 6, 2026. The preview web app and model selection are deployed and
verified. [Open the live demo](https://sketchscaffold-407023111120.asia-south1.run.app).
Release/submission evidence is still being assembled. This document
does not claim that the complete submission/evidence checklist is finished.

## Demo behavior

The [e135575 review fixes](review-e135575.md) align identifier limits, protect
Firestore client initialization, correct the model group's accessible label,
block comparison on unapplied edits, and explicitly close owned HTTP transports.
The updated offline suite has 199 passing tests; frozen benchmark results remain
unchanged. Original 187-test deployment evidence below is retained historically.

- Drag-and-drop PNG/JPEG/WebP upload, with local size/type checks and server-side
  byte/MIME/dimension validation.
- Explicit Gemini Flash Lite / MiniMax M3.1 Flash segmented selector. The choice
  is validated server-side, applies independently to each requested parse or diff,
  and disables model/provider fallback. A new choice never relabels old results.
- Parsed graph and original-image preview, hardened Compose preview/download,
  structured or legacy cached visual claims, and visible discarded live claims.
- Human JSON correction regenerates the graph and Compose with zero model calls
  and clears the previous diff. No automatic correction loop.
- Four saved public examples include original images, recorded model attribution,
  graph renders and diff outputs. They require neither Graphviz nor a provider
  request to open. Their model outputs retain the frozen Phase 5 errors.
- No public stack-execution endpoint, Docker client, socket, or host source mount.

## Quota and hosting boundary

The web demo has a shared cap of 20 actual transport attempts per rolling day and
5/minute, in addition to the unchanged Gemini/NVIDIA provider caps. SDK retries,
schema corrections, and failed transmissions count. Client admission allows two
live operations/minute and 30/day. Rejected admissions do not transmit images.
Firestore transactions persist hosted limits across process/revision restarts;
local runs use SQLite. A hosted app without durable quota configuration refuses
to start. Storage failures stop live work rather than silently disabling limits.

Cloud Run is configured for zero-to-one instances, four concurrent requests,
512 MiB memory, one CPU, and a 300-second request timeout. The direct `run.app`
deployment uses the final platform-added forwarded-IP hop; a new external load
balancer requires revisiting that trust boundary. Client keys are salted hashes;
the app does not record image bytes, graph labels, API keys, or raw IPs in traces.
Cloud infrastructure request logs may record network metadata.

The runtime identity has Firestore data access in this dedicated project and
secret access limited to the two provider keys. It has no deploy/build role.
Keys are transferred through stdin to Secret Manager and excluded from both
container/source upload contexts. The app runs as a non-root container user.

## Cloud resources and billing

- Project: `sketchscaffold-4124` (SketchScaffold), number `407023111120`.
- Region: Mumbai, `asia-south1`.
- Firestore native default database and the `sketchscaffold` image repository.
- Runtime: `sketchscaffold-demo@sketchscaffold-4124.iam.gserviceaccount.com`.
- Monthly project budget: INR 100, current-spend alerts at 50%, 90%, and 100%.
  `EXCLUDE_ALL_CREDITS` ensures credits do not reduce the usage measured for
  alerts. This is a notification budget, not a spending cap. Provider billing is
  separate from GCP; local application caps do not guarantee account entitlements.

Budget configuration follows the [official CLI reference](https://docs.cloud.google.com/sdk/gcloud/reference/billing/budgets/create).
The selected hosted trial models and current account entitlement are not claimed
to be universally free. Actual provider availability is checked by live smoke tests.

The image builds locally and uploads with the owner's existing CLI credentials;
deployment uses an immutable image digest. An additional privileged Cloud Build
account was rejected by approval review and was not created. A test of the
existing Google-managed legacy identity was rejected by Cloud Build before build
execution. Neither workaround granted additional privileges to the runtime.
GitHub continues running offline tests/evaluation; automatic deployment remains
unconfigured pending a separately scoped identity rather than storing owner keys.

## Verification

All 187 offline tests pass locally, including explicit model routing, invalid
choices, size limits without Content-Length, zero-call examples, stale-diff
clearing on edits, atomic restart-safe SQLite caps, client-header spoofing checks,
and propagation of shared budget exhaustion through Gemini. Lint, formatting,
compilation, JavaScript syntax, strict frozen Phase 5 replay and the matched
provider comparison pass. Credential scanning found no configured key values in
versionable files.

Browser verification covered model switching, saved-example provenance, Compose
preview and manual JSON correction with no model calls. Responsive checks covered
desktop and 375-pixel mobile layouts; the narrow-screen tab spacing was corrected.
Public-host verification also passed:

- Gemini and MiniMax each returned HTTP 200 with the exact selected provider/model.
- MiniMax structured visual diff returned HTTP 200; this checks operation, not
  claim accuracy. Smoke outcomes do not replace either frozen benchmark.
- All four saved examples and `/metrics` returned HTTP 200.
- Hosted JSON regeneration succeeded without a model call; an invalid choice
  returned HTTP 422. Actual transport reservations were independently read back
  from Firestore (three after the smoke test).
- The freshly hosted MiniMax graph passed local Docker wiring for HTTP, TCP,
  and database edges, with stack teardown. Wiring is not proof of parse accuracy.

Evidence: [deployment](evidence/phase6/deployment.json),
[hosted parses](evidence/phase6/hosted-smoke.json),
[hosted diff](evidence/phase6/hosted-diff.json),
[local wiring](evidence/phase6/local-wiring.json),
[quota/budget](evidence/phase6/quota-and-budget.json), and
[sanitized cloud JSONL traces](evidence/phase6/request-traces.jsonl).

GitHub [CI passed](https://github.com/Madhesh4124/SketchScaffold/actions/runs/47612520549) for implementation commit `faba6cf`,
including the web tests and quota-free cached evaluations.

## Reproduce

```powershell
python -m pip install -e ".[dev,cloud]"
python -m sketchscaffold.web
python -m pytest -q
python -m ruff check .
python -m eval.run
python -m eval.compare_providers

# Requires the provisioned registry/runtime/secrets and your own cloud identity.
gcloud auth configure-docker asia-south1-docker.pkg.dev
.\scripts\deploy.ps1 -Tag 0.1.1
```

Saved examples are packaged in the installed wheel. Their reproducible source
command is `python -m eval.package_demo`, which reuses the frozen cache and does
not call a provider. Hosted API keys remain in Secret Manager. The deployment
environment file and persistent client salt are kept under ignored
`.sketchscaffold/`; preserve that salt when redeploying from another machine.

Remaining submission work includes the recorded full local walkthrough, review
evidence, release tag, and the final public-link/submission checklist. No phase
completion, remote CI result, or video recording is invented here.
