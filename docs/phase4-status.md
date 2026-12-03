# Phase 4 verification — complete

Implementation includes image validation, Gemini 3.8 Flash parsing with one schema
correction attempt, graph rendering and visual diff, and one stdio MCP server with
the four specified tools. Model output is validated locally before Compose generation.

Offline checks cover image rejection, graph correction, provider request shape,
round-trip diff validation, tool registration, Compose validation, and quota limits.
An HTTP transport test verifies that the sixth request is blocked before transmission.

Final local validation: 59 tests passed, Ruff check and format passed, compilation
and Git whitespace checks passed. Known-graph MCP Compose generation and real
Redis wiring passed in 9.547 seconds with stack teardown. The structured result
is saved in `phase4-known-graph-wiring.json`.

The documented editable install succeeded on Windows. A Python SDK MCP client
initialized the server, listed all four tools, and called Compose generation.
On December 3, 2026, the full live parse-to-wiring run succeeded: the primary
`gemini-3.8-flash` returned HTTP 503, and fallback `gemini-3.5-flash-lite` returned
HTTP 200 and a locally validated graph. MCP Compose generation and the declared
Redis edge wiring passed in 7.437 seconds with teardown. See `phase4-parsed.json`
and `phase4-live-wiring.json`. This run used three HTTP attempts, bringing the
local rolling-day ledger to 16/20 at the time of verification.

The fallback is used only on HTTP 500/502/503/504, preserves structured output,
and shares the primary's request budget. Offline validation after this change:
69 tests passed, Ruff check/format and compilation passed.

Two actual clients subsequently connected and successfully called `generate_compose`:
Codex CLI and MCP Inspector v2.13.0. No Gemini calls were needed for these client
checks. See [client evidence](evidence/phase4/README.md) for the native Inspector
screenshot, Codex raw tool-call records, and a clearly labeled screenshot of the
archived Codex transcript. The latter is not a native terminal screenshot: the
desktop capture helper failed to initialize. No second-client scope cut was used.
All Phase 4 functional requirements and client-call evidence are now recorded.

## Reproduce

Install the project, set `GEMINI_API_KEY` in the ignored `.env`, and start Docker
Desktop. From the repository root:

```powershell
python docs/run_phase4_live.py
python docs/run_phase4_live.py --cached-graph eval/generated/ground_truth/generated_01.json
```

The second command verifies MCP Compose generation and local wiring with known
ground truth and uses no Gemini calls. It does not validate the live parser.
Commands return a nonzero exit status on failure.

The quota ledger in `.sketchscaffold/` caps attempts at 5 per rolling minute and
20 per rolling 24 hours. Failed attempts and SDK retries count. Do not delete the
ledger to bypass limits. Usage by other applications sharing the key is unknown.

`mcp-clients.example.json` shows the Claude-compatible stdio configuration shape;
replace its example paths with your local checkout. For Codex use the same command
and arguments under `[mcp_servers.sketchscaffold]` in the client configuration.
Keep keys in the server `.env`, outside client configuration and version control.
