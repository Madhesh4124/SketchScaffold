# Repository Guidelines

## Project Structure & Module Organization

The target repository is [Madhesh4124/SketchScaffold](https://github.com/Madhesh4124/SketchScaffold). This workspace has the approved design in `SketchScaffold_final_spec.md`; treat it as the scope contract while building the project. The application parses architecture-sketch PNGs into a validated graph, generates Docker Compose scaffolds, renders graphs for round-trip comparison, and exposes the fixed pipeline through one MCP server.

Application modules live in `src/sketchscaffold/`, evaluation data and collection/replay commands in `eval/`, behavioral tests in `tests/`, wiring image sources in `docker_stub/`, evidence in `docs/evidence/`, and CI in `.github/workflows/`. Keep parsing, schema validation, Compose generation, sandbox checks, and visual diff responsibilities distinct.

## Build, Test, and Development Commands

Install with `python -m pip install -e ".[dev]"`; run `python -m pytest -q`, `python -m ruff check .`, `python -m eval.run`, and `python -m eval.fault_injection`. Graphviz (`dot` on PATH or `GRAPHVIZ_DOT`) is required for rendering and render tests. Use `python -m eval.collect` only for explicit live collection; it shares the persistent API cap and can resume completed stages. CI must use cached VLM results so routine evaluation does not consume API quota. The live demo must preview generated Compose only; execute the full stack locally for recorded wiring checks.

## Coding Style & Naming Conventions

Adopt and configure consistent Python formatting and linting when creating the project manifest. Use `snake_case` for Python modules, functions, and variables; name tests for the behavior they cover. Preserve the specified edge identifiers: `http-call`, `tcp-dep`, and `db-connection`.

## Testing Guidelines

Create unit tests for schema validation, parser behavior, Compose generation, and the Docker shim, including negative cases for forbidden settings. Evaluation compares nodes and edges to ground truth and reports node/edge F1, round-trip diff precision, Compose wiring pass rate, and safety. Never make ordinary tests depend on live VLM quota.

## Security & Configuration

Never commit credentials, API keys, proprietary diagrams, customer data, or employer code. Keep VLM keys server-side. Validate Compose against the Pydantic allowlist before generation: pinned images, internal networks, localhost-only published ports, resource limits, and no privileged mode, host mounts, Docker socket, or host networking. Docker access belongs only in the shim, which permits `up`, `down`, `logs`, and `ps`.

VLM selection uses `VLM_PROVIDER=auto|gemini|nvidia`. NVIDIA model capabilities
are enforced in `nvidia.py`; never route images to text-only Lightning. NVIDIA
models share their own ledger (10/minute, 100/rolling day); Gemini remains capped
at 5/minute, 20/rolling day. Record the actual provider/model in evaluation caches.
Use `--workers 2` only for independent samples, and keep ordinary CI quota-free.

Accuracy experiments must use separate cache directories and declared sample
sets; `--no-fallback` prevents model mixing. Preserve the frozen Phase 5 report
and pin its prompt version in CI. Live diff claims are structured and checked
against the graph; keep discarded claims and raw/retained precision visible.
Graph consistency is not proof of source-image correctness. No autonomous
correction loop is introduced.

## Commit & Pull Request Guidelines

The target repository has no commit history or PR convention to follow yet. Use concise imperative commit subjects. PRs should explain the change, link related decisions/issues, report tests and evaluation, and include screenshots for UI or visual-diff changes. Record significant design choices and scope cuts in `DECISIONS.md`.
