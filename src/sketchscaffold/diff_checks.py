"""Discard claims contradicted by the graph; never infer truth about the source image."""

from sketchscaffold.diff_models import DiffReport, DiscardedClaim, ModelDiffReport
from sketchscaffold.labels import node_identity
from sketchscaffold.models import DirectedGraph


def filter_diff_claims(report: ModelDiffReport, graph: DirectedGraph) -> DiffReport:
    by_id = {node.id: node for node in graph.nodes}
    edges = {(edge.source, edge.target, edge.type) for edge in graph.edges}
    kept = {category: [] for category in ("missed_nodes", "extra_nodes", "misread_arrows")}
    discarded = []

    def discard(category, index, claim, reason):
        discarded.append(DiscardedClaim(category=category, index=index, claim=claim, reason=reason))

    def resolve(node_id, label, kind=None):
        if node_id is not None:
            node = by_id.get(node_id)
            if node is None or (kind is not None and node.kind != kind):
                return None, "unknown_or_ambiguous_identity"
            if node_identity(node.label, node.kind) != node_identity(label, node.kind):
                return None, "unknown_or_ambiguous_identity"
            return node, None
        matches = [
            node
            for node in graph.nodes
            if (kind is None or node.kind == kind)
            and node_identity(node.label, node.kind) == node_identity(label, node.kind)
        ]
        return (
            (matches[0], None)
            if len(matches) == 1
            else (None, "unknown_or_ambiguous_identity" if matches else None)
        )

    for category in ("missed_nodes", "extra_nodes"):
        for index, claim in enumerate(getattr(report, category)):
            node, error = resolve(claim.node_id, claim.label, claim.kind)
            if category == "missed_nodes":
                present = any(
                    node_identity(n.label, n.kind) == node_identity(claim.label, claim.kind)
                    for n in graph.nodes
                )
                reason = (
                    "already_present"
                    if present
                    else ("unknown_or_ambiguous_identity" if claim.node_id is not None else None)
                )
            else:
                reason = error or ("node_not_in_graph" if node is None else None)
            if reason:
                discard(category, index, claim, reason)
            else:
                kept[category].append(claim)

    def missed_kind(label):
        matches = [
            node.kind
            for node in kept["missed_nodes"]
            if node_identity(node.label, node.kind) == node_identity(label, node.kind)
        ]
        return matches[0] if len(matches) == 1 else None

    for index, claim in enumerate(report.misread_arrows):
        source, source_error = resolve(claim.source_id, claim.source_label)
        target, target_error = resolve(claim.target_id, claim.target_label)
        reason = source_error or target_error
        source_kind = source.kind if source else missed_kind(claim.source_label)
        target_kind = target.kind if target else missed_kind(claim.target_label)
        if reason is None and (source_kind is None or target_kind is None):
            reason = "unknown_or_ambiguous_identity"
        if reason is None and (
            (
                claim.edge_type == "http-call"
                and (source_kind != "fastapi" or target_kind != "fastapi")
            )
            or (claim.edge_type == "tcp-dep" and source_kind != "fastapi")
            or (
                claim.edge_type == "db-connection"
                and (source_kind != "fastapi" or target_kind not in {"redis", "postgres"})
            )
            or (source is not None and target is not None and source.id == target.id)
            or (
                source is None
                and target is None
                and source_kind == target_kind
                and node_identity(claim.source_label, source_kind or "")
                == node_identity(claim.target_label, target_kind or "")
            )
        ):
            reason = "unsupported_edge_semantics"
        expected = (source.id if source else None, target.id if target else None, claim.edge_type)
        if reason is None:
            if claim.issue in {"missing", "reversed", "wrong_type"} and expected in edges:
                reason = "already_present"
            elif claim.issue == "reversed" and (expected[1], expected[0], expected[2]) not in edges:
                reason = "no_opposite_edge"
            elif claim.issue == "wrong_type" and (
                claim.observed_type is None
                or claim.observed_type == claim.edge_type
                or (expected[0], expected[1], claim.observed_type) not in edges
            ):
                reason = "no_observed_type"
            elif claim.issue == "extra" and expected not in edges:
                reason = "edge_not_in_graph"
        if reason:
            discard("misread_arrows", index, claim, reason)
        else:
            kept["misread_arrows"].append(claim)
    return DiffReport(
        schema_version=report.schema_version,
        **kept,
        uncertain_observations=report.uncertain_observations,
        summary=(
            f"Retained {len(kept['missed_nodes'])} missing-node, "
            f"{len(kept['extra_nodes'])} extra-node and {len(kept['misread_arrows'])} arrow "
            f"claims; discarded {len(discarded)} inconsistent or unresolved claims. "
            "Retained claims still need source-image review."
        ),
        model_summary=report.summary,
        discarded_claims=discarded,
    )
