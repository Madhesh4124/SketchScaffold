"""Render real multi-edge graphs and check the human correction boundary."""

import json
import subprocess

import pytest

from sketchscaffold.compose import validate_compose_yaml
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import GraphRenderError, graph_to_dot, render_graph_png
from sketchscaffold.review import regenerate


def graph():
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": f"api_{i}", "label": f'API {i} "quoted" <tag> \\N', "kind": "fastapi"}
                for i in range(6)
            ],
            "edges": [
                {"source": "api_0", "target": "api_5", "type": "http-call"},
                {"source": "api_0", "target": "api_5", "type": "tcp-dep"},
                {"source": "api_5", "target": "api_0", "type": "http-call"},
                {"source": "api_1", "target": "api_4", "type": "http-call"},
            ],
        }
    )


def test_dot_preserves_parallel_and_opposite_arrows_and_literal_labels():
    source = graph_to_dot(graph())
    assert source.count(" -> ") == 4
    assert '\\"quoted\\" <tag> \\\\N' in source
    assert '"api_5" -> "api_0"' in source
    assert render_graph_png(graph()).startswith(b"\x89PNG")


def test_renderer_reports_missing_graphviz_without_echoing_input(monkeypatch):
    monkeypatch.delenv("GRAPHVIZ_DOT", raising=False)
    monkeypatch.setattr("sketchscaffold.render.shutil.which", lambda value: None)
    with pytest.raises(GraphRenderError, match="Install Graphviz"):
        render_graph_png(graph())


@pytest.mark.parametrize("failure", [OSError(), subprocess.TimeoutExpired("dot", 15)])
def test_renderer_handles_missing_binary_or_timeout(monkeypatch, failure):
    monkeypatch.setenv("GRAPHVIZ_DOT", "test-dot")

    def fail(*args, **kwargs):
        raise failure

    monkeypatch.setattr("sketchscaffold.render.subprocess.run", fail)
    with pytest.raises(GraphRenderError, match="15 seconds"):
        render_graph_png(graph())


def test_human_edit_regenerates_validated_compose_and_render_without_vlm(tmp_path):
    edited = graph().model_dump(mode="json")
    edited["edges"].pop()
    path = tmp_path / "edited.json"
    path.write_text(json.dumps(edited), encoding="utf-8")
    output = tmp_path / "review"
    regenerate(path, output)
    assert json.loads((output / "graph.json").read_text("utf-8")) == edited
    document = validate_compose_yaml((output / "compose.yaml").read_text("utf-8"))
    assert len(document.services) == 6
    assert (output / "rendered.png").read_bytes().startswith(b"\x89PNG")


def test_invalid_human_edit_writes_no_artifacts(tmp_path):
    edited = graph().model_dump(mode="json")
    edited["nodes"][0]["privileged"] = True
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(edited), encoding="utf-8")
    with pytest.raises(ValueError):
        regenerate(path, tmp_path / "review")
    assert not (tmp_path / "review").exists()
