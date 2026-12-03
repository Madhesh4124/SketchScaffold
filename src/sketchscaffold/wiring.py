"""Run generated services and report their declared connectivity checks."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from sketchscaffold.docker_shim import DockerOperationError, DockerShim
from sketchscaffold.models import DirectedGraph

RESULT_MARKER = "SKETCHSCAFFOLD_WIRE_RESULT "


class EdgeWiringResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    source: str
    target: str
    type: Literal["http-call", "tcp-dep", "db-connection"]
    ok: bool
    detail: str = ""


class WiringCheckReport(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["Compose wiring validated", "Compose wiring failed"]
    edges: list[EdgeWiringResult]
    logs: str
    duration_seconds: float


def _parse_results(logs: str) -> dict[tuple[str, str, str], EdgeWiringResult]:
    results = {}
    for line in logs.splitlines():
        marker_index = line.find(RESULT_MARKER)
        if marker_index < 0:
            continue
        try:
            payload = json.loads(line[marker_index + len(RESULT_MARKER) :])
            result = EdgeWiringResult(
                source=payload["source"],
                target=payload["target"],
                type=payload["type"],
                ok=payload["ok"],
                detail=payload.get("error", ""),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            continue
        results[(result.source, result.target, result.type)] = result
    return results


def run_wiring_checks(
    graph: DirectedGraph,
    compose_dir: Path,
    docker: DockerShim | None = None,
) -> WiringCheckReport:
    """Run only the declared edge checks and always tear down the test stack."""
    shim = docker or DockerShim()
    expected = {(edge.source, edge.target, edge.type) for edge in graph.edges}
    started = time.monotonic()
    logs = ""
    results: dict[tuple[str, str, str], EdgeWiringResult] = {}
    failure = ""

    try:
        shim.up(compose_dir)
        deadline = started + 30
        while time.monotonic() < deadline:
            log_result = shim.logs(compose_dir)
            logs = log_result.stdout + log_result.stderr
            results.update(_parse_results(logs))
            if expected.issubset(results) or any(not result.ok for result in results.values()):
                break
            time.sleep(min(0.5, max(0, deadline - time.monotonic())))
    except (DockerOperationError, OSError, ValueError, subprocess.SubprocessError) as exc:
        failure = str(exc)
        if isinstance(exc, DockerOperationError):
            logs = exc.logs
    finally:
        try:
            down = shim.down(compose_dir)
            if down.returncode != 0 and not failure:
                failure = (
                    down.stderr.strip() or f"docker compose down exited with {down.returncode}"
                )
        except (OSError, ValueError, DockerOperationError, subprocess.SubprocessError) as exc:
            if not failure:
                failure = str(exc)

    edge_results = []
    for edge in graph.edges:
        key = (edge.source, edge.target, edge.type)
        result = results.get(key)
        if result is None:
            edge_results.append(
                EdgeWiringResult(
                    source=edge.source,
                    target=edge.target,
                    type=edge.type,
                    ok=False,
                    detail=failure or "edge result was not reported within 30 seconds",
                )
            )
        else:
            edge_results.append(result)

    passed = (
        not failure
        and len(edge_results) == len(graph.edges)
        and all(edge.ok for edge in edge_results)
    )
    if not graph.edges and not failure:
        passed = True
    if failure:
        logs = f"{logs}\n{failure}".strip()
    return WiringCheckReport(
        status="Compose wiring validated" if passed else "Compose wiring failed",
        edges=edge_results,
        logs=logs,
        duration_seconds=round(time.monotonic() - started, 3),
    )
