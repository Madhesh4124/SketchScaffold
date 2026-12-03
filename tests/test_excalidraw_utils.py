"""Round-trip tests for the synthetic Excalidraw fixtures."""

import json

from eval.excalidraw_utils import make_scene, scene_to_graph
from PIL import Image

from sketchscaffold.models import DirectedGraph


def sample_graph() -> DirectedGraph:
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "Web API", "kind": "fastapi"},
                {"id": "cache", "label": "Cache", "kind": "redis"},
                {"id": "store", "label": "Store", "kind": "postgres"},
            ],
            "edges": [
                {"source": "api", "target": "cache", "type": "db-connection"},
                {"source": "api", "target": "store", "type": "tcp-dep"},
            ],
        }
    )


def test_scene_round_trip_preserves_graph() -> None:
    graph = sample_graph()

    recovered = scene_to_graph(make_scene(graph, seed=42))

    assert recovered.model_dump(mode="json") == graph.model_dump(mode="json")


def test_scene_arrows_are_bound_to_both_nodes() -> None:
    scene = make_scene(sample_graph(), seed=3)
    arrows = [element for element in scene["elements"] if element["type"] == "arrow"]

    assert len(arrows) == 2
    assert all(arrow["startBinding"] and arrow["endBinding"] for arrow in arrows)


def test_scene_extraction_rejects_unbound_arrow() -> None:
    scene = make_scene(sample_graph(), seed=3)
    arrow = next(element for element in scene["elements"] if element["type"] == "arrow")
    arrow["endBinding"] = None

    try:
        scene_to_graph(scene)
    except ValueError as exc:
        assert "missing a bound endpoint" in str(exc)
    else:
        raise AssertionError("unbound arrow should be rejected")


def test_generated_png_is_rendered_from_excalidraw() -> None:
    image_path = "eval/generated/images/generated_01.png"
    with Image.open(image_path) as image:
        assert image.format == "PNG"
        assert image.width > 0 and image.height > 0


def test_generated_scene_is_valid_json() -> None:
    scene = make_scene(sample_graph(), seed=9)

    assert json.loads(json.dumps(scene))["type"] == "excalidraw"
