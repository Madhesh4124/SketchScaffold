# Phase 4 verification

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
Live parsing reached Gemini but returned HTTP 503 on December 3, 2026. This is
not a successful parse-to-wiring result. Two actual client tool-call screenshots
are still outstanding. Phase 4 remains in progress until those criteria are met.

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
