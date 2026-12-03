# Phase 4 client evidence

Captured December 3, 2026 against the local SketchScaffold stdio server.
Both clients called `generate_compose` with a single FastAPI node and no edges.
The returned Compose preview used the pinned stub image and internal network.
These checks used no Gemini calls and did not start Docker containers.

## Codex CLI

- [Raw tool-call records](codex-tool-call.jsonl): original JSONL records selected
  from the real CLI run, including request, completed result, and null error.
- [Transcript screenshot](codex-transcript.png): browser screenshot of the
  [read-only archive view](codex-transcript-view.html). This is explicitly an
  archived transcript rendering, **not a native terminal UI screenshot**.
- The CLI used an ephemeral server configuration, enabled only
  `generate_compose`, and preapproved only that preview operation. User config
  files were not modified. The first attempt connected but was denied by the
  client's noninteractive approval policy; the scoped invocation then succeeded.

## MCP Inspector v2.13.0

- [Actual Inspector UI screenshot](inspector-tool-call.png): connected server,
  four-tool catalog, successful result, and `TOOLS/CALL generate_compose` marked OK.
- [Session text](inspector-session.txt): text captured from that same rendered UI.
- Launched the official `@modelcontextprotocol/inspector` web client with a local
  read-only session config. Entered the graph in its schema form and clicked
  Execute Tool. The Inspector authentication token is excluded from the evidence.

## Capture provenance and limits

The Windows computer-use helper failed to initialize after a reset and retry.
The browser helper failed with the same kernel-assets error. Screenshots were
therefore captured using an isolated headless Edge browser. The Inspector image
shows its actual running interface; the Codex image shows a labeled archive view
of its genuine output. Screenshots were not composited or painted to simulate
client success. Raw records accompany the images so results are independently
inspectable. SHA-256 hashes are in `manifest.json`.

Claude Code was also attempted but returned a billing error before any tool call;
it is **not** counted as a successful client. Codex CLI and Inspector are the two
successful clients. Native terminal screenshots can supplement this evidence
later if required by an external reviewer.

## Reproduce

Install SketchScaffold, configure the stdio command and working directory in the
client, and call `generate_compose` with:

```json
{"graph":{"nodes":[{"id":"api","label":"Client evidence API","kind":"fastapi"}],"edges":[]}}
```

For Inspector, use `npx @modelcontextprotocol/inspector@2.13.0 --web --config
<local-config.json>`, connect, select Tools → generate_compose, enter the graph
object, and execute. Adapt `docs/mcp-clients.example.json` to your local checkout.
For Codex, use the same command/args/cwd under `mcp_servers.sketchscaffold`;
restrict `enabled_tools` to `["generate_compose"]` and set
`tools.generate_compose.approval_mode = "approve"` for the verification session.
The complete live parse-to-wiring evidence is linked in the Phase 4 report.
