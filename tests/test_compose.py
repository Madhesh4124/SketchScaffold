"""Tests for fixed Compose generation and configuration safety boundaries."""

import json

import pytest
import yaml
from pydantic import ValidationError

from sketchscaffold.compose import generate_compose, validate_compose_yaml
from sketchscaffold.models import DirectedGraph


@pytest.fixture
def graph() -> DirectedGraph:
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "API", "kind": "fastapi"},
                {"id": "web", "label": "Web", "kind": "fastapi"},
                {"id": "cache", "label": "Cache", "kind": "redis"},
                {"id": "store", "label": "Store", "kind": "postgres"},
            ],
            "edges": [
                {"source": "api", "target": "web", "type": "http-call"},
                {"source": "api", "target": "cache", "type": "db-connection"},
                {"source": "api", "target": "cache", "type": "tcp-dep"},
                {"source": "api", "target": "store", "type": "db-connection"},
            ],
        }
    )


def test_generated_compose_is_allowlisted_and_has_expected_service_config(graph, tmp_path) -> None:
    artifacts = generate_compose(graph, tmp_path)
    validated = validate_compose_yaml(artifacts.compose_yaml)
    payload = yaml.safe_load(artifacts.compose_yaml)

    assert len(validated.services) == 4
    assert payload["networks"]["sketchscaffold"]["internal"] is True
    assert set(payload["volumes"]) == {"redis-cache-data", "postgres-store-data"}
    assert payload["services"]["store"]["user"] == "999:999"
    assert payload["services"]["cache"]["user"] == "999:999"
    assert "/var/run/postgresql:rw,noexec,nosuid,size=16m" in payload["services"]["store"]["tmpfs"]
    assert payload["volumes"]["postgres-store-data"] == {
        "driver": "local",
        "driver_opts": {
            "type": "tmpfs",
            "device": "tmpfs",
            "o": "size=64m,uid=999,gid=999,mode=0700",
        },
    }
    assert all(service["read_only"] is True for service in payload["services"].values())
    assert all(service["cap_drop"] == ["ALL"] for service in payload["services"].values())
    assert all(
        service["pids_limit"] > 0 and service["mem_limit"]
        for service in payload["services"].values()
    )
    assert all(
        "build" not in service and "ports" not in service
        for service in payload["services"].values()
    )
    assert json.loads(payload["services"]["api"]["environment"]["EDGES_JSON"]) == [
        {
            "source": "api",
            "target": "web",
            "target_kind": "fastapi",
            "type": "http-call",
            "password": None,
        },
        {
            "source": "api",
            "target": "cache",
            "target_kind": "redis",
            "type": "db-connection",
            "password": "sketchscaffold-local-only",
        },
        {
            "source": "api",
            "target": "cache",
            "target_kind": "redis",
            "type": "tcp-dep",
            "password": None,
        },
        {
            "source": "api",
            "target": "store",
            "target_kind": "postgres",
            "type": "db-connection",
            "password": "sketchscaffold-local-only",
        },
    ]
    assert (tmp_path / "compose.yaml").read_text(encoding="utf-8") == artifacts.compose_yaml
    assert json.loads((tmp_path / "config.json").read_text(encoding="utf-8")) == artifacts.config


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda data: data["services"]["api"].update(privileged=True), "extra_forbidden"),
        (lambda data: data["services"]["api"].update(cap_add=["SYS_ADMIN"]), "extra_forbidden"),
        (lambda data: data["services"]["api"].update(network_mode="host"), "extra_forbidden"),
        (
            lambda data: data["services"]["api"].update(
                volumes=["/var/run/docker.sock:/docker.sock"]
            ),
            "only named data volumes",
        ),
        (lambda data: data["services"]["api"].update(ports=["0.0.0.0:8080:8000"]), "127.0.0.1"),
        (
            lambda data: data["services"]["api"].update(image="python:latest"),
            "approved, version-pinned",
        ),
        (lambda data: data["services"]["api"].update(build="."), "extra_forbidden"),
        (lambda data: data["services"]["api"].pop("mem_limit"), "Field required"),
        (lambda data: data["networks"]["sketchscaffold"].update(internal=False), "literal_error"),
        (lambda data: data["services"]["api"].update(command=["sh", "-c", "id"]), "stub services"),
    ],
)
def test_compose_allowlist_rejects_forbidden_configuration(graph, mutation, message) -> None:
    payload = yaml.safe_load(generate_compose(graph).compose_yaml)
    mutation(payload)

    with pytest.raises((ValidationError, ValueError), match=message):
        validate_compose_yaml(yaml.safe_dump(payload))


def test_rejects_invalid_yaml() -> None:
    with pytest.raises(ValueError, match="valid YAML"):
        validate_compose_yaml("services: [unterminated")


def test_multiple_databases_receive_private_named_volumes() -> None:
    graph = DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "API", "kind": "fastapi"},
                {"id": "cache_a", "label": "Cache A", "kind": "redis"},
                {"id": "cache_b", "label": "Cache B", "kind": "redis"},
            ],
            "edges": [],
        }
    )

    document = validate_compose_yaml(generate_compose(graph).compose_yaml)

    assert set(document.volumes) == {"redis-cache_a-data", "redis-cache_b-data"}
