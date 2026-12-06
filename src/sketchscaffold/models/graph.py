"""Allowlisted graph schema for architecture sketches."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ServiceKind = Literal["fastapi", "redis", "postgres"]
EdgeType = Literal["http-call", "tcp-dep", "db-connection"]
MAX_SERVICE_ID_LENGTH = 63


class ServiceNode(BaseModel):
    """A service represented in the architecture graph."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=MAX_SERVICE_ID_LENGTH, pattern=r"^[a-z][a-z0-9_-]*$")
    label: str = Field(min_length=1, max_length=80)
    kind: ServiceKind


class DirectedEdge(BaseModel):
    """A directed, typed dependency between two services."""

    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    source: str = Field(min_length=1, max_length=MAX_SERVICE_ID_LENGTH)
    target: str = Field(min_length=1, max_length=MAX_SERVICE_ID_LENGTH)
    type: EdgeType


class DirectedGraph(BaseModel):
    """A bounded graph accepted by downstream generation and evaluation."""

    model_config = ConfigDict(extra="forbid", strict=True)

    nodes: list[ServiceNode] = Field(min_length=1, max_length=20)
    edges: list[DirectedEdge] = Field(max_length=40)

    @model_validator(mode="after")
    def validate_graph(self) -> "DirectedGraph":
        by_id = {node.id: node for node in self.nodes}
        if len(by_id) != len(self.nodes):
            raise ValueError("node ids must be unique")

        seen_edges: set[tuple[str, str, str]] = set()
        for edge in self.edges:
            if edge.source not in by_id or edge.target not in by_id:
                raise ValueError("edge endpoints must reference existing nodes")
            if edge.source == edge.target:
                raise ValueError("self-dependencies are not supported")

            identity = (edge.source, edge.target, edge.type)
            if identity in seen_edges:
                raise ValueError("duplicate edges are not supported")
            seen_edges.add(identity)

            source = by_id[edge.source]
            target = by_id[edge.target]
            if edge.type == "http-call" and (source.kind != "fastapi" or target.kind != "fastapi"):
                raise ValueError("http-call edges must connect FastAPI services")
            if edge.type == "tcp-dep" and source.kind != "fastapi":
                raise ValueError("tcp-dep edges must originate at a FastAPI service")
            if edge.type == "db-connection" and (
                source.kind != "fastapi" or target.kind not in {"redis", "postgres"}
            ):
                raise ValueError("db-connection edges must connect FastAPI to Redis or Postgres")

        return self
