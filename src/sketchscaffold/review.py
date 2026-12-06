"""Regenerate local review artifacts from a human-edited, schema-validated graph."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sketchscaffold.compose import generate_compose
from sketchscaffold.images import validate_image_bytes
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import graph_to_dot, render_graph_png


def regenerate(graph_path: Path, output_dir: Path, image_path: Path | None = None) -> None:
    graph = DirectedGraph.model_validate_json(graph_path.read_text("utf-8"))
    original = image_path.read_bytes() if image_path else None
    if original is not None:
        validate_image_bytes(original)
    # Validate and render before writing any output.
    rendered = render_graph_png(graph)
    compose = generate_compose(graph)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "graph.json").write_text(graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
    (output_dir / "graph.dot").write_text(graph_to_dot(graph), encoding="utf-8")
    (output_dir / "rendered.png").write_bytes(rendered)
    (output_dir / "compose.yaml").write_text(compose.compose_yaml, encoding="utf-8")
    (output_dir / "config.json").write_text(json.dumps(compose.config, indent=2), encoding="utf-8")
    if original is not None:
        (output_dir / "original.image").write_bytes(original)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    regenerate(args.graph, args.output, args.image)
    print(f"Regenerated graph, render and Compose preview in {args.output}")


if __name__ == "__main__":
    main()
