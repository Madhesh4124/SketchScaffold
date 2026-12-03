"""Tests for Docker command restrictions and failure cleanup behavior."""

import subprocess

import pytest

from sketchscaffold.compose import generate_compose
from sketchscaffold.docker_shim import DockerOperationError, DockerShim
from sketchscaffold.models import DirectedGraph


def _compose_dir(tmp_path):
    graph = DirectedGraph.model_validate(
        {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}
    )
    generate_compose(graph, tmp_path)
    return tmp_path


def _operation(command: list[str]) -> str:
    return command[command.index("-f") + 2]


def test_shim_only_invokes_the_four_permitted_compose_operations(tmp_path, monkeypatch) -> None:
    compose_dir = _compose_dir(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    shim = DockerShim()

    shim.up(compose_dir)
    shim.logs(compose_dir)
    shim.ps(compose_dir)
    shim.down(compose_dir)

    assert [_operation(command) for command, _ in calls] == ["up", "logs", "ps", "down"]
    up_command, up_kwargs = calls[0]
    assert (
        "--wait-timeout" in up_command
        and up_command[up_command.index("--wait-timeout") + 1] == "30"
    )
    assert up_kwargs["timeout"] == 30
    assert all(command[:2] == ["docker", "compose"] for command, _ in calls)


def test_shim_rejects_build_without_running_docker(tmp_path, monkeypatch) -> None:
    compose_dir = _compose_dir(tmp_path)
    monkeypatch.setattr(
        subprocess, "run", lambda *_args, **_kwargs: pytest.fail("Docker was invoked")
    )

    with pytest.raises(ValueError, match="not allowed"):
        DockerShim()._invoke("build", compose_dir, timeout=30)  # type: ignore[arg-type]


def test_failed_up_surfaces_logs_and_calls_down(tmp_path, monkeypatch) -> None:
    compose_dir = _compose_dir(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        operation = _operation(command)
        calls.append(operation)
        if operation == "up":
            return subprocess.CompletedProcess(command, 1, "", "failed")
        return subprocess.CompletedProcess(command, 0, "service-1 startup error", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(DockerOperationError, match="startup error") as error:
        DockerShim().up(compose_dir)

    assert error.value.logs == "service-1 startup error"
    assert calls == ["up", "logs", "down"]


def test_timed_out_up_collects_logs_then_cleans_up(tmp_path, monkeypatch) -> None:
    compose_dir = _compose_dir(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        operation = _operation(command)
        calls.append(operation)
        if operation == "up":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return subprocess.CompletedProcess(command, 0, "last container output", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(DockerOperationError, match="30 seconds") as error:
        DockerShim().up(compose_dir)

    assert "last container output" in str(error.value)
    assert calls == ["up", "logs", "down"]
