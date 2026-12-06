"""Quota-free graph metrics and explicit human adjudication of visual claims."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable

from sketchscaffold.diff_models import DiffReport, LegacyDiffReport
from sketchscaffold.labels import node_identity
from sketchscaffold.models import DirectedGraph

CLAIM_CATEGORIES = ("missed_nodes", "extra_nodes", "misread_arrows")


def json_sha256(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def prf(tp: int, fp: int, fn: int) -> dict:
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 1.0,
    }


def aggregate_prf(scores: Iterable[dict]) -> dict:
    scores = list(scores)
    return prf(*(sum(score[key] for score in scores) for key in ("tp", "fp", "fn")))


def score_graph(expected: DirectedGraph, predicted: DirectedGraph | None) -> dict:
    """Match labels/kinds one to one, then score directed, typed edges via that map.

    IDs are parser-local. Repeated labels prefer exact IDs, then sorted IDs;
    no fuzzy or topology-based matching is used to boost the result.
    """
    if predicted is None:
        return {
            "nodes": prf(0, 0, len(expected.nodes)),
            "edges": prf(0, 0, len(expected.edges)),
        }
    expected_groups, predicted_groups = defaultdict(list), defaultdict(list)
    for node in expected.nodes:
        expected_groups[node_identity(node.label, node.kind)].append(node.id)
    for node in predicted.nodes:
        predicted_groups[node_identity(node.label, node.kind)].append(node.id)
    mapping = {}
    for identity, predicted_ids in predicted_groups.items():
        expected_ids = set(expected_groups[identity])
        common = expected_ids & set(predicted_ids)
        mapping.update({item: item for item in common})
        mapping.update(zip(sorted(set(predicted_ids) - common), sorted(expected_ids - common)))
    expected_edges = {(edge.source, edge.target, edge.type) for edge in expected.edges}
    correct_edges = sum(
        (mapping.get(edge.source), mapping.get(edge.target), edge.type) in expected_edges
        for edge in predicted.edges
    )
    return {
        "nodes": prf(
            len(mapping), len(predicted.nodes) - len(mapping), len(expected.nodes) - len(mapping)
        ),
        "edges": prf(
            correct_edges, len(predicted.edges) - correct_edges, len(expected.edges) - correct_edges
        ),
    }


def diff_claims(report: DiffReport | LegacyDiffReport, include_discarded=False) -> list[dict]:
    def text(claim):
        return (
            claim
            if isinstance(claim, str)
            else json.dumps(claim.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        )

    claims = [
        {"category": category, "index": index, "text": text(claim)}
        for category in CLAIM_CATEGORIES
        for index, claim in enumerate(getattr(report, category))
    ]
    if include_discarded and isinstance(report, DiffReport):
        claims.extend(
            {
                "category": "discarded/" + item.category,
                "index": item.index,
                "text": text(item.claim),
            }
            for item in report.discarded_claims
        )
    return claims


def score_diff(report: DiffReport | LegacyDiffReport, review: dict | None) -> dict:
    """Never infer correctness from model prose, uncertainty, or its own summary."""
    claims = diff_claims(report, include_discarded=True)
    retained = diff_claims(report)
    verdicts = [] if review is None else review["verdicts"]
    if review is not None:
        if review.get("diff_sha256") != json_sha256(report.model_dump(mode="json")):
            raise ValueError("Diff review is stale: report hash differs")
        if not review.get("reviewer", "").strip():
            raise ValueError("Diff review must name its reviewer")
    seen, real, judged, raw_real, raw_judged = set(), 0, 0, 0, 0
    for verdict in verdicts:
        claim = {key: verdict[key] for key in ("category", "index", "text")}
        key = (claim["category"], claim["index"])
        if claim not in claims or key in seen:
            raise ValueError("Diff review contains an unknown or duplicate claim")
        seen.add(key)
        decision = verdict["real_error"]
        if decision is not None and type(decision) is not bool:
            raise ValueError("real_error must be true, false or null")
        if decision is not None:
            if not verdict.get("note", "").strip():
                raise ValueError("Judged claims require an evidence note")
            raw_judged += 1
            raw_real += int(decision)
            if not claim["category"].startswith("discarded/"):
                judged += 1
                real += int(decision)
    result = {
        "flagged": len(retained),
        "judged": judged,
        "real_errors": real,
        "phantom_claims": judged - real,
        "unreviewed": len(retained) - judged,
        "precision": real / judged if judged else None,
        "uncertain": len(report.uncertain_observations),
    }
    if isinstance(report, DiffReport):
        result.update(
            raw_flagged=len(claims),
            raw_judged=raw_judged,
            raw_real_errors=raw_real,
            raw_unreviewed=len(claims) - raw_judged,
            raw_precision=raw_real / raw_judged if raw_judged else None,
            suppressed=len(report.discarded_claims),
            suppressed_real_errors=raw_real - real,
        )
    return result
