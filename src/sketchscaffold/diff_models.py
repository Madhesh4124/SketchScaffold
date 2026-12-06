"""Versioned visual claims. Legacy reports remain readable for frozen evaluation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sketchscaffold.models.graph import EdgeType, ServiceKind


class StrictClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LegacyDiffReport(StrictClaim):
    missed_nodes: list[str]
    extra_nodes: list[str]
    misread_arrows: list[str]
    uncertain_observations: list[str]
    summary: str


class NodeClaim(StrictClaim):
    node_id: str | None
    label: str = Field(min_length=1, max_length=80)
    kind: ServiceKind
    evidence: str = Field(min_length=1, max_length=600)


class ArrowClaim(StrictClaim):
    source_id: str | None
    target_id: str | None
    source_label: str = Field(min_length=1, max_length=80)
    target_label: str = Field(min_length=1, max_length=80)
    edge_type: EdgeType
    issue: Literal["missing", "reversed", "wrong_type", "extra"]
    observed_type: EdgeType | None
    evidence: str = Field(min_length=1, max_length=600)


class ModelDiffReport(StrictClaim):
    schema_version: Literal["structured-v1"]
    missed_nodes: list[NodeClaim] = Field(max_length=20)
    extra_nodes: list[NodeClaim] = Field(max_length=20)
    misread_arrows: list[ArrowClaim] = Field(max_length=40)
    uncertain_observations: list[str] = Field(max_length=40)
    summary: str = Field(max_length=2000)


class DiscardedClaim(StrictClaim):
    category: Literal["missed_nodes", "extra_nodes", "misread_arrows"]
    index: int = Field(ge=0)
    claim: NodeClaim | ArrowClaim
    reason: str


class DiffReport(ModelDiffReport):
    # Computed by Python only. Never requested from the VLM.
    discarded_claims: list[DiscardedClaim] = Field(default_factory=list)
    model_summary: str = ""


def response_schema() -> dict:
    schema = ModelDiffReport.model_json_schema()
    definitions = schema.get("$defs", {})

    def inline(value):
        if isinstance(value, list):
            return [inline(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            return inline(definitions[value["$ref"].rsplit("/", 1)[1]])
        result = {key: inline(item) for key, item in value.items() if key not in {"$defs", "title"}}
        if "const" in result:
            result["enum"] = [result.pop("const")]
        return result

    return inline(schema)


def parse_diff_report(payload: dict) -> DiffReport | LegacyDiffReport:
    if "schema_version" in payload:
        return DiffReport.model_validate(payload)
    return LegacyDiffReport.model_validate(payload)
