# Review of e135575 and corrective verification

December 6, 2026. The user supplied a verification snapshot and code review of
`e135575`. Its original author/model is unspecified. The findings below were
reproduced and addressed locally; this record does not claim a PR review,
independent reviewer identity, or a screenshot that does not exist.

| Finding | Resolution | Evidence |
|---|---|---|
| Graph IDs allowed 64 characters while Compose allowed 63 | Node IDs and edge endpoints now share a 63-character bound. Invalid graph input fails at validation with HTTP 422. | Boundary generation tests for FastAPI, Redis and Postgres; HTTP regeneration rejection test. |
| Concurrent lazy Firestore client initialization | A per-budget lock protects initialization. Failure releases the lock and leaves no client cached, allowing a later attempt. | Eight simultaneous workers receive one client; failed initialization can recover. |
| Model label targeted a nonexistent input | The visible model label now names the segmented control group with `aria-labelledby`. Buttons retain their native semantics and pressed state. | Browser accessibility tree exposes the named group and both choices. |
| Unapplied JSON edits could spend quota on the old graph | Dirty edits block comparison and provide an apply/revert message. Reverting or successfully regenerating restores comparison. The editor is disabled during operations. | Real browser checks: comparison enabled before edits, disabled after edits, enabled after revert and after apply. No VLM requests made. |
| SDK close might leave custom HTTP clients open | Confirmed in installed GenAI 2.33.0: SDK close leaves caller-supplied HTTPX clients open. GeminiProvider now closes its own SDK client and transport explicitly, including transport cleanup after initialization failure. Web cleanup calls the provider's ownership-aware close method. | Real SDK initialization/closure with no network calls; failure cleanup; injected SDK ownership; web success/failure cleanup tests. |

The SDK behavior was checked in installed code and the
[official SDK source](https://github.com/googleapis/python-genai/blob/main/google/genai/_api_client.py).
Injected SDK clients remain the injecting caller's responsibility. Repeated
provider cleanup is safe, and the owned transport closes even if SDK cleanup
raises. No prompt, scorer, evaluation ground truth, or frozen result was changed.

The fixes are deployed as image `0.1.2`, revision `sketchscaffold-00002-qhb`.
Hosted checks confirmed 63-character regeneration returns 200 and 64-character
input returns 422, and the public UI blocks comparison on pending edits. These
checks consumed zero VLM calls. [Deployment verification](evidence/review-e135575/hosted-verification.json)
and [passing GitHub CI](https://github.com/Madhesh4124/SketchScaffold/actions/runs/47614649588)
record implementation commit `551265e`.

## Firestore retention note

The initialization race is fixed. Firestore `client-<hash>` documents still have
no automatic expiry policy. This remains an accepted demo-scale retention limit,
not a claim that Firestore purges old documents. The rolling request counts still
exclude timestamps older than 24 hours. A future TTL policy needs an expiry
timestamp beyond the last active 24-hour window so cleanup cannot reset a valid
rate-limit window. No TTL policy or cloud IAM change was made for this review.

## Verification

- Full offline suite: 199 passed, with Graphviz configured through `GRAPHVIZ_DOT`.
- Ruff check/format, JavaScript syntax and compilation: passed.
- Frozen Phase 5 report and both controlled fault replays: passed unchanged.
- Cached model comparisons: passed; no model quota consumed.
- Browser regression checks used saved examples and zero-call regeneration.
- [Machine-readable verification](evidence/review-e135575/validation.json).

Graphviz remains an explicit development prerequisite. On this Windows checkout:

```powershell
$env:GRAPHVIZ_DOT = (Resolve-Path '.sketchscaffold/tools/graphviz/Graphviz-16.1.2-win64/bin/dot.exe').Path
python -m pytest -q
```

The bundled executable is ignored local tooling, not a repository dependency.
Other machines should install Graphviz and put `dot` on PATH or set the override.

## Submission status

The evidence summary now links existing source-understanding records and this
review/fix record. The recorded walkthrough, PR-review screenshot if required by
the challenge, tagged release, and final public/incognito submission checklist
remain open. The documented accuracy limitations and human-review requirement
remain unchanged.
