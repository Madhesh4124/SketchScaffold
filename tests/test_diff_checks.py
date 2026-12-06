"""Graph contradictions are blocked without treating image interpretations as proven."""

import json

import pytest

from sketchscaffold.diff_checks import filter_diff_claims
from sketchscaffold.diff_models import ModelDiffReport, response_schema
from sketchscaffold.evaluation import diff_claims, json_sha256, score_diff
from sketchscaffold.models import DirectedGraph


@pytest.fixture
def graph():
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "API 1", "kind": "fastapi"},
                {"id": "worker", "label": "Worker 2", "kind": "fastapi"},
                {"id": "cache", "label": "Cache 1", "kind": "redis"},
            ],
            "edges": [
                {"source": "api", "target": "worker", "type": "http-call"},
                {"source": "api", "target": "cache", "type": "db-connection"},
            ],
        }
    )


def arrow(**changes):
    return {
        "source_id": "api",
        "target_id": "worker",
        "source_label": "API 1",
        "target_label": "Worker 2",
        "edge_type": "http-call",
        "issue": "missing",
        "observed_type": None,
        "evidence": "Original stroke and arrowhead",
        **changes,
    }


def report(**changes):
    return ModelDiffReport.model_validate(
        {
            "schema_version": "structured-v1",
            "missed_nodes": [],
            "extra_nodes": [],
            "misread_arrows": [],
            "uncertain_observations": [],
            "summary": "Model's interpretation; not graph-validated",
            **changes,
        }
    )


@pytest.mark.parametrize(
    "claim,reason",
    [
        (arrow(), "already_present"),
        (arrow(issue="reversed"), "already_present"),
        (
            arrow(
                source_id="worker",
                source_label="Worker 2",
                target_id="cache",
                target_label="Cache 1",
                edge_type="db-connection",
                issue="reversed",
            ),
            "no_opposite_edge",
        ),
        (
            arrow(
                issue="extra",
                source_id="worker",
                source_label="Worker 2",
                target_id="api",
                target_label="API 1",
            ),
            "edge_not_in_graph",
        ),
        (
            arrow(
                target_id="cache",
                target_label="Cache 1",
                edge_type="tcp-dep",
                issue="wrong_type",
                observed_type="http-call",
            ),
            "no_observed_type",
        ),
        (arrow(source_label="API 2"), "unknown_or_ambiguous_identity"),
        (arrow(target_id="cache", target_label="Cache 1"), "unsupported_edge_semantics"),
    ],
)
def test_contradictory_or_unresolvable_arrow_is_discarded_with_original_evidence(
    graph, claim, reason
):
    result = filter_diff_claims(report(misread_arrows=[claim]), graph)
    assert result.misread_arrows == []
    assert result.discarded_claims[0].claim.model_dump(mode="json") == claim
    assert result.discarded_claims[0].reason == reason
    assert result.discarded_claims[0].index == 0
    assert result.model_summary == "Model's interpretation; not graph-validated"
    assert result.summary != result.model_summary


@pytest.mark.parametrize(
    "claim",
    [
        arrow(issue="extra"),
        arrow(
            issue="reversed",
            source_id="worker",
            source_label="Worker 2",
            target_id="api",
            target_label="API 1",
        ),
        arrow(
            target_id="cache",
            target_label="Cache 1",
            edge_type="tcp-dep",
            issue="wrong_type",
            observed_type="db-connection",
        ),
        arrow(
            source_id="worker",
            source_label="Worker 2",
            target_id="cache",
            target_label="Cache 1",
            edge_type="db-connection",
        ),
    ],
)
def test_graph_consistent_arrow_is_retained_without_claiming_source_truth(graph, claim):
    before = graph.model_dump(mode="json")
    result = filter_diff_claims(report(misread_arrows=[claim]), graph)
    assert graph.model_dump(mode="json") == before
    assert result.misread_arrows[0].model_dump(mode="json") == claim
    assert not result.discarded_claims
    assert "source-image review" in result.summary


def test_missing_nodes_and_edges_can_refer_to_an_original_only_service(graph):
    node = {
        "node_id": None,
        "label": "Database 3",
        "kind": "postgres",
        "evidence": "Original has another database box",
    }
    claim = arrow(target_id=None, target_label="Database 3", edge_type="db-connection")
    result = filter_diff_claims(report(missed_nodes=[node], misread_arrows=[claim]), graph)
    assert result.missed_nodes[0].label == "Database 3"
    assert len(result.misread_arrows) == 1
    assert not result.discarded_claims
    without_node = filter_diff_claims(report(misread_arrows=[claim]), graph)
    assert without_node.discarded_claims[0].reason == "unknown_or_ambiguous_identity"


def test_node_claims_require_correct_graph_membership(graph):
    known = {"node_id": "cache", "label": "Cache 1", "kind": "redis", "evidence": "A node"}
    unknown = {"node_id": None, "label": "Ghost", "kind": "fastapi", "evidence": "A node"}
    result = filter_diff_claims(report(missed_nodes=[known], extra_nodes=[unknown, known]), graph)
    assert not result.missed_nodes
    assert result.extra_nodes[0].node_id == "cache"
    assert [item.reason for item in result.discarded_claims] == [
        "already_present",
        "node_not_in_graph",
    ]


def test_missing_node_cannot_introduce_a_self_dependency(graph):
    node = {"node_id": None, "label": "Other API", "kind": "fastapi", "evidence": "A box"}
    claim = arrow(
        source_id=None, target_id=None, source_label="Other API", target_label="Other API"
    )
    result = filter_diff_claims(report(missed_nodes=[node], misread_arrows=[claim]), graph)
    assert result.discarded_claims[0].reason == "unsupported_edge_semantics"


def test_duplicate_labels_require_ids_instead_of_arbitrary_node_assignment(graph):
    payload = graph.model_dump(mode="json")
    payload["nodes"].append({"id": "replica", "label": "Worker 2", "kind": "fastapi"})
    duplicate = DirectedGraph.model_validate(payload)
    claim = arrow(target_id=None, issue="extra")
    result = filter_diff_claims(report(misread_arrows=[claim]), duplicate)
    assert result.discarded_claims[0].reason == "unknown_or_ambiguous_identity"
    identified = filter_diff_claims(report(misread_arrows=[arrow(issue="extra")]), duplicate)
    assert identified.misread_arrows[0].target_id == "worker"


def test_raw_and_delivered_precision_are_separate_and_all_filtered_is_not_perfect(graph):
    result = filter_diff_claims(report(misread_arrows=[arrow(), arrow(issue="extra")]), graph)
    assert score_diff(result, None)["raw_unreviewed"] == 2
    claims = diff_claims(result, include_discarded=True)
    review = {
        "diff_sha256": json_sha256(result.model_dump(mode="json")),
        "reviewer": "Fixture",
        "verdicts": [
            {
                **claim,
                "real_error": not claim["category"].startswith("discarded/"),
                "note": "Known synthetic source truth",
            }
            for claim in claims
        ],
    }
    score = score_diff(result, review)
    assert score["raw_precision"] == 0.5
    assert score["precision"] == 1
    assert score["suppressed"] == 1
    assert score["raw_unreviewed"] == 0
    empty = filter_diff_claims(report(misread_arrows=[arrow()]), graph)
    assert score_diff(empty, None)["precision"] is None
    assert score_diff(empty, None)["raw_unreviewed"] == 1


def test_response_schema_excludes_locally_computed_fields_and_inlines_claim_definitions():
    schema = response_schema()
    assert "discarded_claims" not in schema["properties"]
    assert "model_summary" not in schema["properties"]
    assert "$ref" not in json.dumps(schema)
    assert schema["properties"]["misread_arrows"]["items"]["properties"]["issue"]["enum"] == [
        "missing",
        "reversed",
        "wrong_type",
        "extra",
    ]
