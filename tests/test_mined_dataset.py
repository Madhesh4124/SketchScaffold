"""Validation tests for the licensed mined evaluation subset."""

import json
from pathlib import Path

from eval.import_mined import MINED, import_sample

from sketchscaffold.models import DirectedGraph


def test_mined_scenes_have_complete_bindings_and_valid_graphs() -> None:
    annotations = json.loads((MINED / "annotations.json").read_text(encoding="utf-8"))
    assert len(annotations) == 5

    for annotation in annotations:
        graph, manifest = import_sample(annotation)
        assert isinstance(graph, DirectedGraph)
        assert manifest["all_arrows_bound"] is True
        assert manifest["source_arrows"] >= manifest["annotated_arrows"]
        assert manifest["license"] == "MIT"
        assert (MINED / annotation["source"]["license_file"]).is_file()


def test_mined_ground_truth_and_rendered_images_exist() -> None:
    manifest = json.loads((MINED / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest) == 5
    for sample in manifest:
        assert Path(sample["ground_truth"]).is_file()
        assert Path(sample["image"]).is_file()
        graph = DirectedGraph.model_validate_json(Path(sample["ground_truth"]).read_text())
        assert len(graph.nodes) == sample["nodes"]
        assert len(graph.edges) == sample["edges"]
