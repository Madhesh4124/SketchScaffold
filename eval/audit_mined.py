"""List public Excalidraw files whose arrows are all attached to both endpoints."""

import argparse
import json
from pathlib import Path


def inspect_scene(path: Path, root: Path) -> dict[str, int | str] | None:
    try:
        scene = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None

    elements = scene.get("elements", [])
    arrows = [element for element in elements if element.get("type") == "arrow"]
    if not arrows:
        return None

    bound = sum(
        bool(arrow.get("startBinding")) and bool(arrow.get("endBinding")) for arrow in arrows
    )
    text_by_container = {
        element.get("containerId"): str(element.get("text", "")).replace("\n", " / ")
        for element in elements
        if element.get("type") == "text" and element.get("containerId")
    }

    def shape_label(shape: dict) -> str:
        direct = text_by_container.get(shape.get("id"))
        if direct:
            return direct
        x1, y1 = shape.get("x", 0), shape.get("y", 0)
        x2, y2 = x1 + shape.get("width", 0), y1 + shape.get("height", 0)
        contained = []
        for text in elements:
            if text.get("type") != "text":
                continue
            cx = text.get("x", 0) + text.get("width", 0) / 2
            cy = text.get("y", 0) + text.get("height", 0) / 2
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                contained.append((cy, str(text.get("text", "")).replace("\n", " / ")))
        return " | ".join(label for _, label in sorted(contained))

    return {
        "path": path.relative_to(root).as_posix(),
        "shapes": sum(
            element.get("type") in {"rectangle", "ellipse", "diamond"} for element in elements
        ),
        "shape_labels": [
            {"id": element.get("id"), "label": shape_label(element)}
            for element in elements
            if element.get("type") in {"rectangle", "ellipse", "diamond"}
        ],
        "arrows": len(arrows),
        "bound_arrows": bound,
        "arrow_bindings": [
            {
                "id": arrow.get("id"),
                "start": (arrow.get("startBinding") or {}).get("elementId"),
                "end": (arrow.get("endBinding") or {}).get("elementId"),
                "label": text_by_container.get(arrow.get("id"), ""),
            }
            for arrow in arrows
        ],
        "eligible": int(bound == len(arrows)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path, help="Root of the audited public repository")
    args = parser.parse_args()
    root = args.repository.resolve()

    reports = [
        report
        for path in sorted(root.rglob("*.excalidraw"))
        if ".git" not in path.parts
        if (report := inspect_scene(path, root)) is not None
    ]
    print(json.dumps(reports, indent=2))
    print(f"\nEligible files: {sum(item['eligible'] for item in reports)} / {len(reports)}")


if __name__ == "__main__":
    main()
