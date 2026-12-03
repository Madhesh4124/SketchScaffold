"""Create and read the small Excalidraw subset used by the evaluation set."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from sketchscaffold.models import DirectedGraph

CANVAS_SIZE = (1100, 760)
NODE_SIZE = (220, 120)
NODE_KINDS = {"fastapi", "redis", "postgres"}
EDGE_TYPES = {"http-call", "tcp-dep", "db-connection"}
NODE_COLORS = {"fastapi": "#d8e8ff", "redis": "#e2f3df", "postgres": "#f4e6d5"}


def scene_to_graph(scene: dict) -> DirectedGraph:
    """Extract graph truth from bound shapes, text containers, and labeled arrows."""
    elements = scene.get("elements")
    if not isinstance(elements, list):
        raise ValueError("scene elements must be a list")

    text_by_container: dict[str, str] = {}
    for element in elements:
        if element.get("type") == "text" and isinstance(element.get("containerId"), str):
            text_by_container[element["containerId"]] = str(element.get("text", "")).strip()

    nodes = []
    service_shape_ids: set[str] = set()
    for element in elements:
        if element.get("type") not in {"rectangle", "ellipse", "diamond"}:
            continue
        shape_id = element.get("id")
        lines = text_by_container.get(shape_id, "").splitlines()
        if len(lines) < 2 or lines[-1].strip().lower() not in NODE_KINDS:
            continue
        label = " ".join(line.strip() for line in lines[:-1] if line.strip())
        nodes.append({"id": shape_id, "label": label, "kind": lines[-1].strip().lower()})
        service_shape_ids.add(shape_id)

    edges = []
    for element in elements:
        if element.get("type") != "arrow":
            continue
        start = element.get("startBinding")
        end = element.get("endBinding")
        if not start or not end:
            raise ValueError(f"arrow {element.get('id')} is missing a bound endpoint")
        source = start.get("elementId")
        target = end.get("elementId")
        if source not in service_shape_ids or target not in service_shape_ids:
            continue
        edge_type = text_by_container.get(element.get("id"), "").strip().lower()
        if edge_type not in EDGE_TYPES:
            raise ValueError(f"arrow {element.get('id')} has an unsupported edge label")
        edges.append({"source": source, "target": target, "type": edge_type})

    return DirectedGraph.model_validate({"nodes": nodes, "edges": edges})


def make_scene(graph: DirectedGraph, seed: int) -> dict:
    """Build an editable Excalidraw JSON scene with labels and bound arrows."""
    rng = random.Random(seed)
    positions = _layout(len(graph.nodes), rng)
    node_positions = {node.id: positions[index] for index, node in enumerate(graph.nodes)}
    arrows_by_node = {node.id: [] for node in graph.nodes}
    for index, edge in enumerate(graph.edges):
        arrow_id = f"edge_{index:02d}"
        arrows_by_node[edge.source].append({"id": arrow_id, "type": "arrow"})
        arrows_by_node[edge.target].append({"id": arrow_id, "type": "arrow"})

    elements: list[dict] = []
    for node in graph.nodes:
        x, y = node_positions[node.id]
        text_id = f"text_{node.id}"
        elements.append(
            {
                "id": node.id,
                "type": "rectangle",
                "x": x - NODE_SIZE[0] / 2,
                "y": y - NODE_SIZE[1] / 2,
                "width": NODE_SIZE[0],
                "height": NODE_SIZE[1],
                "angle": 0,
                "strokeColor": "#282828",
                "backgroundColor": NODE_COLORS[node.kind],
                "fillStyle": "hachure",
                "strokeWidth": 2,
                "strokeStyle": "solid",
                "roughness": 1,
                "opacity": 100,
                "groupIds": [],
                "frameId": None,
                "index": "a1",
                "roundness": {"type": 3},
                "seed": rng.randrange(1, 2**31),
                "version": 1,
                "versionNonce": rng.randrange(1, 2**31),
                "isDeleted": False,
                "boundElements": [{"id": text_id, "type": "text"}, *arrows_by_node[node.id]],
                "updated": 0,
                "link": None,
                "locked": False,
            }
        )
        elements.append(
            {
                "id": text_id,
                "type": "text",
                "x": x - NODE_SIZE[0] / 2 + 16,
                "y": y - 40,
                "width": NODE_SIZE[0] - 32,
                "height": 80,
                "angle": 0,
                "strokeColor": "#1c1c1c",
                "backgroundColor": "transparent",
                "fillStyle": "hachure",
                "strokeWidth": 1,
                "strokeStyle": "solid",
                "roughness": 0,
                "opacity": 100,
                "groupIds": [],
                "frameId": None,
                "index": "a2",
                "roundness": None,
                "seed": rng.randrange(1, 2**31),
                "version": 1,
                "versionNonce": rng.randrange(1, 2**31),
                "isDeleted": False,
                "text": f"{node.label}\n{node.kind}",
                "fontSize": 18,
                "fontFamily": 1,
                "textAlign": "center",
                "verticalAlign": "middle",
                "baseline": 48,
                "containerId": node.id,
                "originalText": f"{node.label}\n{node.kind}",
                "lineHeight": 1.25,
                "updated": 0,
                "link": None,
                "locked": False,
            }
        )

    for index, edge in enumerate(graph.edges):
        arrow_id = f"edge_{index:02d}"
        label_id = f"text_{arrow_id}"
        source_x, source_y = node_positions[edge.source]
        target_x, target_y = node_positions[edge.target]
        dx, dy = target_x - source_x, target_y - source_y
        if abs(dy) < NODE_SIZE[1] / 2:
            lane_direction = -1 if source_y < CANVAS_SIZE[1] / 2 else 1
            source_point = (source_x, source_y + lane_direction * NODE_SIZE[1] / 2)
            target_point = (target_x, target_y + lane_direction * NODE_SIZE[1] / 2)
            low_x, high_x = sorted((source_x, target_x))
            has_obstacle = any(
                low_x < node_positions[node.id][0] < high_x
                and abs(node_positions[node.id][1] - source_y) < NODE_SIZE[1]
                for node in graph.nodes
                if node.id not in {edge.source, edge.target}
            )
            if has_obstacle:
                lane_y = source_y + lane_direction * (NODE_SIZE[1] / 2 + 40 + (index % 3) * 22)
                route_points = [source_point, (source_x, lane_y), (target_x, lane_y), target_point]
                label_y = lane_y - 22
            else:
                route_points = [source_point, target_point]
                label_y = source_y - NODE_SIZE[1] / 2 - 32
            label_x = (source_x + target_x) / 2 - 62
        else:
            distance = (dx**2 + dy**2) ** 0.5 or 1
            unit_x, unit_y = dx / distance, dy / distance
            gap = min(
                NODE_SIZE[0] / 2 / abs(unit_x) if unit_x else float("inf"),
                NODE_SIZE[1] / 2 / abs(unit_y) if unit_y else float("inf"),
            )
            source_point = (source_x + unit_x * gap, source_y + unit_y * gap)
            target_point = (target_x - unit_x * gap, target_y - unit_y * gap)
            route_points = [source_point, target_point]
            label_x = (source_point[0] + target_point[0]) / 2 + 34
            label_y = (source_point[1] + target_point[1]) / 2 - 16

        arrow_x = min(point[0] for point in route_points)
        arrow_y = min(point[1] for point in route_points)
        arrow_width = max(point[0] for point in route_points) - arrow_x
        arrow_height = max(point[1] for point in route_points) - arrow_y
        elements.append(
            {
                "id": arrow_id,
                "type": "arrow",
                "x": arrow_x,
                "y": arrow_y,
                "width": arrow_width,
                "height": arrow_height,
                "angle": 0,
                "strokeColor": "#282828",
                "backgroundColor": "transparent",
                "fillStyle": "hachure",
                "strokeWidth": 2,
                "strokeStyle": "solid",
                "roughness": 1,
                "opacity": 100,
                "groupIds": [],
                "frameId": None,
                "index": "a0",
                "roundness": {"type": 2},
                "seed": rng.randrange(1, 2**31),
                "version": 1,
                "versionNonce": rng.randrange(1, 2**31),
                "isDeleted": False,
                "points": [[point[0] - arrow_x, point[1] - arrow_y] for point in route_points],
                "lastCommittedPoint": None,
                "startBinding": {"elementId": edge.source, "focus": 0, "gap": 4},
                "endBinding": {"elementId": edge.target, "focus": 0, "gap": 4},
                "startArrowhead": None,
                "endArrowhead": "arrow",
                "elbowed": False,
                "boundElements": [{"id": label_id, "type": "text"}],
                "updated": 0,
                "link": None,
                "locked": False,
            }
        )
        label = edge.type
        elements.append(
            {
                "id": label_id,
                "type": "text",
                "x": label_x,
                "y": label_y,
                "width": 124,
                "height": 28,
                "angle": 0,
                "strokeColor": "#343434",
                "backgroundColor": "#fffdf8",
                "fillStyle": "solid",
                "strokeWidth": 1,
                "strokeStyle": "solid",
                "roughness": 0,
                "opacity": 100,
                "groupIds": [],
                "frameId": None,
                "index": "a3",
                "roundness": None,
                "seed": rng.randrange(1, 2**31),
                "version": 1,
                "versionNonce": rng.randrange(1, 2**31),
                "isDeleted": False,
                "text": label,
                "fontSize": 14,
                "fontFamily": 1,
                "textAlign": "center",
                "verticalAlign": "middle",
                "baseline": 17,
                "containerId": arrow_id,
                "originalText": label,
                "lineHeight": 1.25,
                "updated": 0,
                "link": None,
                "locked": False,
            }
        )

    return {
        "type": "excalidraw",
        "version": 2,
        "source": "https://excalidraw.com",
        "elements": elements,
        "appState": {"viewBackgroundColor": "#fffdf8", "gridSize": None},
        "files": {},
    }


def render_png(graph: DirectedGraph, path: Path, seed: int) -> None:
    """Render a readable hand-drawn-style preview for each generated graph."""
    rng = random.Random(seed)
    image = Image.new("RGB", CANVAS_SIZE, "#fffdf8")
    draw = ImageDraw.Draw(image)
    nodes = graph.nodes
    positions = _layout(len(nodes), random.Random(seed))
    coords = {node.id: positions[index] for index, node in enumerate(nodes)}
    regular_font = _font(18)
    small_font = _font(14)

    for edge_index, edge in enumerate(graph.edges):
        start_x, start_y = coords[edge.source]
        target_x, target_y = coords[edge.target]
        ux, uy = _unit(target_x - start_x, target_y - start_y)
        start_x += ux * 94
        start_y += uy * 46
        end_x = target_x - ux * 100
        end_y = target_y - uy * 50
        _rough_line(draw, (start_x, start_y), (end_x, end_y), rng)
        _arrow_head(draw, end_x, end_y, ux, uy)
        label = edge.type
        label_x, label_y = (start_x + end_x) / 2, (start_y + end_y) / 2 - 17
        bounds = draw.textbbox((0, 0), label, font=small_font)
        width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        draw.rounded_rectangle(
            (label_x - width / 2 - 5, label_y - 2, label_x + width / 2 + 5, label_y + height + 3),
            radius=5,
            fill="#fffdf8",
        )
        draw.text((label_x - width / 2, label_y), label, fill="#363636", font=small_font)

    for node in nodes:
        center_x, center_y = coords[node.id]
        x1, y1 = center_x - 94, center_y - 45
        x2, y2 = center_x + 94, center_y + 45
        color = NODE_COLORS[node.kind]
        for _ in range(2):
            jittered = (
                x1 + rng.uniform(-2, 2),
                y1 + rng.uniform(-2, 2),
                x2 + rng.uniform(-2, 2),
                y2 + rng.uniform(-2, 2),
            )
            draw.rounded_rectangle(jittered, radius=16, fill=color, outline="#282828", width=3)
        title = _fit_text(node.label, regular_font, NODE_SIZE[0] - 24, draw)
        kind = node.kind
        title_box = draw.textbbox((0, 0), title, font=regular_font)
        kind_box = draw.textbbox((0, 0), kind, font=small_font)
        title_x = center_x - (title_box[2] - title_box[0]) / 2
        kind_x = center_x - (kind_box[2] - kind_box[0]) / 2
        draw.text((title_x, center_y - 18), title, fill="#202020", font=regular_font)
        draw.text((kind_x, center_y + 7), kind, fill="#555555", font=small_font)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)


def _layout(count: int, rng: random.Random) -> list[tuple[float, float]]:
    columns = min(4, max(1, count))
    positions = []
    for index in range(count):
        row, column = divmod(index, columns)
        row_count = min(columns, count - row * columns)
        start_x = CANVAS_SIZE[0] / 2 - (row_count - 1) * 245 / 2
        positions.append(
            (
                start_x + column * 245 + rng.uniform(-15, 15),
                (220 if row == 0 else 590) + rng.uniform(-20, 20),
            )
        )
    return positions


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for font_name in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_text(
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    draw: ImageDraw.ImageDraw,
) -> str:
    words = text.split()
    while words and draw.textbbox((0, 0), " ".join(words), font=font)[2] > max_width:
        words.pop()
    candidate = " ".join(words)
    return candidate if candidate == text else f"{candidate[: max(0, len(candidate) - 1)]}…"


def _unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy) or 1
    return dx / length, dy / length


def _rough_line(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    rng: random.Random,
) -> None:
    sx, sy = start
    ex, ey = end
    dx, dy = ex - sx, ey - sy
    points = []
    for index in range(9):
        ratio = index / 8
        points.append((sx + dx * ratio + rng.uniform(-2, 2), sy + dy * ratio + rng.uniform(-2, 2)))
    draw.line(points, fill="#333333", width=3, joint="curve")


def _arrow_head(draw: ImageDraw.ImageDraw, x: float, y: float, ux: float, uy: float) -> None:
    length, half_width = 14, 7
    bx, by = x - ux * length, y - uy * length
    px, py = -uy * half_width, ux * half_width
    draw.polygon([(x, y), (bx + px, by + py), (bx - px, by - py)], fill="#333333")
