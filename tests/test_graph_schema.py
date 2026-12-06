"""Tests for the allowlisted architecture graph schema."""

import pytest
from pydantic import ValidationError

from sketchscaffold.models import DirectedGraph


def graph_payload() -> dict:
    return {
        "nodes": [
            {"id": "api", "label": "API", "kind": "fastapi"},
            {"id": "cache", "label": "Cache", "kind": "redis"},
            {"id": "store", "label": "Store", "kind": "postgres"},
        ],
        "edges": [
            {"source": "api", "target": "cache", "type": "db-connection"},
            {"source": "api", "target": "store", "type": "db-connection"},
        ],
    }


def test_accepts_valid_graph() -> None:
    graph = DirectedGraph.model_validate(graph_payload())

    assert len(graph.nodes) == 3
    assert {edge.type for edge in graph.edges} == {"db-connection"}


@pytest.mark.parametrize("kind", ["fastapi", "redis", "postgres"])
def test_maximum_graph_id_is_accepted_by_compose_for_every_service_kind(kind):
    from sketchscaffold.compose import generate_compose, validate_compose_yaml

    node_id = "a" * 63
    graph = DirectedGraph.model_validate(
        {"nodes": [{"id": node_id, "label": "Boundary service", "kind": kind}], "edges": []}
    )
    document = validate_compose_yaml(generate_compose(graph).compose_yaml)
    assert node_id in document.services


def test_rejects_64_character_ids_before_generation():
    with pytest.raises(ValidationError, match="at most 63"):
        DirectedGraph.model_validate(
            {"nodes": [{"id": "a" * 64, "label": "Too long", "kind": "fastapi"}], "edges": []}
        )


@pytest.mark.parametrize("extra", [{"image": "unsafe:latest"}, {"command": "sh"}])
def test_rejects_unrecognized_node_fields(extra: dict) -> None:
    payload = graph_payload()
    payload["nodes"][0].update(extra)

    with pytest.raises(ValidationError):
        DirectedGraph.model_validate(payload)


def test_rejects_unsupported_service_kind() -> None:
    payload = graph_payload()
    payload["nodes"][0]["kind"] = "rabbitmq"

    with pytest.raises(ValidationError):
        DirectedGraph.model_validate(payload)


def test_rejects_duplicate_node_ids() -> None:
    payload = graph_payload()
    payload["nodes"][1]["id"] = "api"

    with pytest.raises(ValidationError, match="node ids must be unique"):
        DirectedGraph.model_validate(payload)


def test_rejects_missing_edge_endpoint() -> None:
    payload = graph_payload()
    payload["edges"][0]["target"] = "missing"

    with pytest.raises(ValidationError, match="existing nodes"):
        DirectedGraph.model_validate(payload)


def test_rejects_self_dependency() -> None:
    payload = graph_payload()
    payload["edges"] = [{"source": "api", "target": "api", "type": "http-call"}]

    with pytest.raises(ValidationError, match="self-dependencies"):
        DirectedGraph.model_validate(payload)


def test_rejects_duplicate_edges() -> None:
    payload = graph_payload()
    payload["edges"].append(payload["edges"][0].copy())

    with pytest.raises(ValidationError, match="duplicate edges"):
        DirectedGraph.model_validate(payload)


def test_rejects_semantically_invalid_http_call() -> None:
    payload = graph_payload()
    payload["edges"] = [{"source": "api", "target": "cache", "type": "http-call"}]

    with pytest.raises(ValidationError, match="FastAPI services"):
        DirectedGraph.model_validate(payload)


def test_rejects_semantically_invalid_database_direction() -> None:
    payload = graph_payload()
    payload["edges"] = [{"source": "cache", "target": "api", "type": "db-connection"}]

    with pytest.raises(ValidationError, match="FastAPI to Redis or Postgres"):
        DirectedGraph.model_validate(payload)


def test_rejects_graphs_outside_size_limits() -> None:
    payload = graph_payload()
    payload["nodes"] = [
        {"id": f"api_{index}", "label": f"API {index}", "kind": "fastapi"} for index in range(21)
    ]

    with pytest.raises(ValidationError):
        DirectedGraph.model_validate(payload)
