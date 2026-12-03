"""Tests for connectivity result parsing and report construction."""

import json

from sketchscaffold.docker_shim import DockerResult
from sketchscaffold.models import DirectedGraph
from sketchscaffold.wiring import RESULT_MARKER, run_wiring_checks


class FakeDockerShim:
    def __init__(self, logs: str) -> None:
        self.output = logs
        self.operations = []

    def up(self, _compose_dir):
        self.operations.append("up")

    def logs(self, _compose_dir):
        self.operations.append("logs")
        return DockerResult("logs", 0, self.output, "")

    def down(self, _compose_dir):
        self.operations.append("down")
        return DockerResult("down", 0, "", "")


def test_wiring_report_requires_each_declared_edge_and_always_cleans_up(tmp_path) -> None:
    graph = DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "API", "kind": "fastapi"},
                {"id": "web", "label": "Web", "kind": "fastapi"},
                {"id": "cache", "label": "Cache", "kind": "redis"},
                {"id": "store", "label": "Store", "kind": "postgres"},
            ],
            "edges": [
                {"source": "api", "target": "web", "type": "http-call"},
                {"source": "api", "target": "cache", "type": "tcp-dep"},
                {"source": "api", "target": "cache", "type": "db-connection"},
                {"source": "api", "target": "store", "type": "db-connection"},
            ],
        }
    )
    events = [edge.model_dump() | {"ok": True} for edge in graph.edges]
    output = "\n".join(f"api-1 | {RESULT_MARKER}{json.dumps(event)}" for event in events)
    shim = FakeDockerShim(output)

    report = run_wiring_checks(graph, tmp_path, docker=shim)

    assert report.status == "Compose wiring validated"
    assert all(edge.ok for edge in report.edges)
    assert {edge.type for edge in report.edges} == {
        "http-call",
        "tcp-dep",
        "db-connection",
    }
    assert shim.operations == ["up", "logs", "down"]


def test_wiring_report_surfaces_docker_up_error(tmp_path) -> None:
    graph = DirectedGraph.model_validate(
        {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}
    )

    class FailedShim(FakeDockerShim):
        def up(self, _compose_dir):
            self.operations.append("up")
            raise OSError("Docker engine unavailable")

    shim = FailedShim("")
    report = run_wiring_checks(graph, tmp_path, docker=shim)

    assert report.status == "Compose wiring failed"
    assert "Docker engine unavailable" in report.logs
    assert shim.operations == ["up", "down"]
