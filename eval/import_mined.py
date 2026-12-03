"""Validate source diagrams and produce normalized graph ground truth."""

import json
from pathlib import Path

from sketchscaffold.models import DirectedGraph

ROOT = Path(__file__).resolve().parents[1]
MINED = ROOT / "eval" / "mined"


def import_sample(annotation: dict) -> tuple[DirectedGraph, dict]:
    scene_path = MINED / annotation["scene"]
    scene = json.loads(scene_path.read_text(encoding="utf-8-sig"))
    elements = scene.get("elements")
    if not isinstance(elements, list):
        raise ValueError(f"{annotation['id']}: scene elements must be a list")

    element_ids = {element.get("id") for element in elements}
    id_to_node = {}
    node_records = []
    for node in annotation["nodes"]:
        for element_id in node["element_ids"]:
            if element_id not in element_ids:
                raise ValueError(f"{annotation['id']}: unknown element id {element_id}")
            if element_id in id_to_node:
                raise ValueError(f"{annotation['id']}: duplicate mapping for {element_id}")
            id_to_node[element_id] = node["id"]
        node_records.append({key: node[key] for key in ("id", "label", "kind")})

    arrows = [element for element in elements if element.get("type") == "arrow"]
    for arrow in arrows:
        if not arrow.get("startBinding") or not arrow.get("endBinding"):
            raise ValueError(
                f"{annotation['id']}: arrow {arrow.get('id')} is not bound at both ends"
            )

    arrow_types = annotation["edge_types"]
    scene_arrow_ids = {arrow["id"] for arrow in arrows}
    unknown_arrows = set(arrow_types) - scene_arrow_ids
    if unknown_arrows:
        raise ValueError(f"{annotation['id']}: unknown annotated arrows {sorted(unknown_arrows)}")

    edges = []
    for arrow in arrows:
        if arrow["id"] not in arrow_types:
            continue
        source_id = arrow["startBinding"].get("elementId")
        target_id = arrow["endBinding"].get("elementId")
        if source_id not in id_to_node or target_id not in id_to_node:
            raise ValueError(
                f"{annotation['id']}: annotated arrow {arrow['id']} has an unmapped endpoint"
            )
        edges.append(
            {
                "source": id_to_node[source_id],
                "target": id_to_node[target_id],
                "type": arrow_types[arrow["id"]],
            }
        )

    graph = DirectedGraph.model_validate({"nodes": node_records, "edges": edges})
    record = {
        "id": annotation["id"],
        "source": "mined",
        "repository": annotation["source"]["repository"],
        "commit": annotation["source"]["commit"],
        "license": annotation["source"]["license"],
        "license_file": f"eval/mined/{annotation['source']['license_file']}",
        "scene": f"eval/mined/{annotation['scene']}",
        "image": f"eval/mined/images/{Path(annotation['scene']).stem}.png",
        "ground_truth": f"eval/mined/ground_truth/{annotation['id']}.json",
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "all_arrows_bound": True,
        "annotated_arrows": len(edges),
        "source_arrows": len(arrows),
    }
    return graph, record


def generate() -> list[dict]:
    annotations = json.loads((MINED / "annotations.json").read_text(encoding="utf-8"))
    (MINED / "ground_truth").mkdir(parents=True, exist_ok=True)
    manifest = []
    for annotation in annotations:
        graph, record = import_sample(annotation)
        output = MINED / "ground_truth" / f"{annotation['id']}.json"
        output.write_text(graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
        manifest.append(record)
    (MINED / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    samples = generate()
    print(f"Imported {len(samples)} mined scenes into {MINED}")
