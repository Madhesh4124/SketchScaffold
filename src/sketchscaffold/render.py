"""Render validated graphs with Graphviz, routing arrows around service nodes."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import textwrap

from sketchscaffold.images import validate_image_bytes
from sketchscaffold.models import DirectedGraph

COLORS = {"fastapi": "#d8e8ff", "redis": "#e2f3df", "postgres": "#f4e6d5"}
RENDER_VERSION = "graphviz-v2-ids-polyline"
SUPPORTED_RENDER_VERSIONS = {"graphviz-v1", RENDER_VERSION}


class GraphRenderError(ValueError):
    """Graphviz is unavailable or failed to produce a bounded PNG."""


def _quote(value: str) -> str:
    # Quoted DOT strings keep HTML, quotes, slashes and newlines literal.
    return json.dumps(value, ensure_ascii=False)


def graph_to_dot(graph: DirectedGraph) -> str:
    graph = DirectedGraph.model_validate(graph.model_dump(mode="json"))
    lines = [
        "digraph architecture {",
        'graph [rankdir=LR, bgcolor="#fffdf8", pad=0.4, nodesep=0.65, '
        'ranksep=1.4, splines=polyline, dpi=120, size="14,14", ratio=compress];',
        'node [shape=box, style="rounded,filled", fontname="Arial", fontsize=17, '
        'margin="0.24,0.16", color="#282828", penwidth=1.6];',
        'edge [fontname="Arial", fontsize=12, color="#3c3c3c", arrowsize=0.9];',
    ]
    for node in sorted(graph.nodes, key=lambda item: item.id):
        wrapped = "\n".join(textwrap.wrap(node.label, width=28))
        label = f"{wrapped}\n[{node.kind}]\nid: {node.id}"
        lines.append(
            f"{_quote(node.id)} [label={_quote(label)}, fillcolor={_quote(COLORS[node.kind])}];"
        )
    for edge in sorted(graph.edges, key=lambda item: (item.source, item.target, item.type)):
        lines.append(f"{_quote(edge.source)} -> {_quote(edge.target)} [label={_quote(edge.type)}];")
    lines.append("}")
    return "\n".join(lines)


def render_graph_png(graph: DirectedGraph) -> bytes:
    source = graph_to_dot(graph)
    executable = os.environ.get("GRAPHVIZ_DOT") or shutil.which("dot")
    if not executable:
        raise GraphRenderError("Install Graphviz and add dot to PATH, or set GRAPHVIZ_DOT")
    try:
        result = subprocess.run(
            [executable, "-Tpng"],
            input=source.encode("utf-8"),
            capture_output=True,
            timeout=15,
            check=True,
            shell=False,
        )
        validate_image_bytes(result.stdout, "image/png")
    except (OSError, subprocess.SubprocessError, ValueError):
        raise GraphRenderError("Graphviz could not render a valid PNG within 15 seconds") from None
    return result.stdout
