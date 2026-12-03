"""Generate deterministic Excalidraw sketches with programmatic ground truth."""

import json
from pathlib import Path

from eval.excalidraw_utils import make_scene, scene_to_graph
from sketchscaffold.models import DirectedGraph

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "eval" / "generated"


def build_graphs() -> list[DirectedGraph]:
    graphs = []
    for case_index in range(15):
        api_count = 1 + case_index % 4
        nodes = [
            {"id": f"api_{index + 1}", "label": _api_label(case_index, index), "kind": "fastapi"}
            for index in range(api_count)
        ]
        if case_index % 2 == 0:
            nodes.append({"id": "cache", "label": "Session Cache", "kind": "redis"})
        if case_index % 3 != 0:
            nodes.append({"id": "database", "label": "Primary Store", "kind": "postgres"})
        if len(nodes) == api_count:
            nodes.append({"id": "cache", "label": "Session Cache", "kind": "redis"})

        edges = [
            {"source": f"api_{index + 1}", "target": f"api_{index + 2}", "type": "http-call"}
            for index in range(api_count - 1)
        ]
        if any(node["kind"] == "redis" for node in nodes):
            edges.append({"source": "api_1", "target": "cache", "type": "db-connection"})
        if any(node["kind"] == "postgres" for node in nodes):
            source = f"api_{api_count}"
            edges.append({"source": source, "target": "database", "type": "db-connection"})
        if api_count > 2 and case_index % 2 == 1:
            edges.append({"source": "api_1", "target": f"api_{api_count}", "type": "http-call"})
        if api_count > 1 and case_index % 3 == 2:
            target = "cache" if any(node["kind"] == "redis" for node in nodes) else "database"
            edges.append({"source": f"api_{api_count - 1}", "target": target, "type": "tcp-dep"})

        graphs.append(DirectedGraph.model_validate({"nodes": nodes, "edges": edges}))
    return graphs


def generate() -> list[dict[str, str | int]]:
    (OUTPUT / "scenes").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "images").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "ground_truth").mkdir(parents=True, exist_ok=True)
    manifest = []

    for index, graph in enumerate(build_graphs(), start=1):
        sample_id = f"generated_{index:02d}"
        seed = 7400 + index
        scene = make_scene(graph, seed)
        recovered = scene_to_graph(scene)
        if recovered.model_dump(mode="json") != graph.model_dump(mode="json"):
            raise ValueError(f"round-trip scene extraction changed {sample_id} ground truth")

        scene_path = OUTPUT / "scenes" / f"{sample_id}.excalidraw"
        image_path = OUTPUT / "images" / f"{sample_id}.png"
        graph_path = OUTPUT / "ground_truth" / f"{sample_id}.json"
        scene_path.write_text(json.dumps(scene, indent=2) + "\n", encoding="utf-8")
        graph_path.write_text(graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
        manifest.append(
            {
                "id": sample_id,
                "source": "generated",
                "license": "Project-generated",
                "scene": scene_path.relative_to(ROOT).as_posix(),
                "image": image_path.relative_to(ROOT).as_posix(),
                "ground_truth": graph_path.relative_to(ROOT).as_posix(),
                "nodes": len(graph.nodes),
                "edges": len(graph.edges),
            }
        )

    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def _api_label(case_index: int, api_index: int) -> str:
    names = ["Web API", "Worker API", "Profile API", "Search API"]
    suffix = f" {case_index + 1}" if api_index > 0 else ""
    return f"{names[api_index % len(names)]}{suffix}"


if __name__ == "__main__":
    generated = generate()
    print(f"Generated {len(generated)} sketches in {OUTPUT}")
