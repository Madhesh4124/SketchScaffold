"""Render a compact graph image for round-trip comparison."""

from __future__ import annotations

import math
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from sketchscaffold.models import DirectedGraph

CANVAS_WIDTH = 1400
NODE_WIDTH = 250
NODE_HEIGHT = 116
COLUMN_GAP = 330
ROW_GAP = 235
COLORS = {"fastapi": "#d8e8ff", "redis": "#e2f3df", "postgres": "#f4e6d5"}


def render_graph_png(graph: DirectedGraph) -> bytes:
    graph = DirectedGraph.model_validate(graph.model_dump(mode="json"))
    columns = min(4, len(graph.nodes))
    rows = (len(graph.nodes) + columns - 1) // columns
    height = max(360, 140 + rows * ROW_GAP)
    image = Image.new("RGB", (CANVAS_WIDTH, height), "#fffdf8")
    draw = ImageDraw.Draw(image)
    title_font = _font(20)
    type_font = _font(15)
    edge_font = _font(13)
    positions: dict[str, tuple[float, float]] = {}

    for index, node in enumerate(graph.nodes):
        row, column = divmod(index, columns)
        row_columns = min(columns, len(graph.nodes) - row * columns)
        row_width = (row_columns - 1) * COLUMN_GAP
        left = (CANVAS_WIDTH - row_width - NODE_WIDTH) / 2 + column * COLUMN_GAP
        top = 72 + row * ROW_GAP
        positions[node.id] = (left + NODE_WIDTH / 2, top + NODE_HEIGHT / 2)

    for edge in graph.edges:
        start = positions[edge.source]
        end = positions[edge.target]
        _draw_arrow(draw, start, end, edge.type, edge_font)

    for node in graph.nodes:
        center_x, center_y = positions[node.id]
        left = center_x - NODE_WIDTH / 2
        top = center_y - NODE_HEIGHT / 2
        draw.rounded_rectangle(
            (left, top, left + NODE_WIDTH, top + NODE_HEIGHT),
            radius=16,
            fill=COLORS[node.kind],
            outline="#282828",
            width=3,
        )
        label_lines = _wrap_label(node.label, 26)
        label_block_height = len(label_lines) * 23 + 20
        label_top = center_y - label_block_height / 2
        for line_index, line in enumerate(label_lines):
            box = draw.textbbox((0, 0), line, font=title_font)
            draw.text(
                (center_x - (box[2] - box[0]) / 2, label_top + line_index * 23),
                line,
                fill="#202020",
                font=title_font,
            )
        kind_box = draw.textbbox((0, 0), node.kind, font=type_font)
        draw.text(
            (center_x - (kind_box[2] - kind_box[0]) / 2, center_y + 35),
            node.kind,
            fill="#555555",
            font=type_font,
        )

    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap_label(label: str, width: int) -> list[str]:
    words = label.split()
    lines: list[str] = []
    line = ""
    for word in words:
        if line and len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    if not lines:
        lines = [label]
    return lines[:3]


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str,
    font: ImageFont.ImageFont,
) -> None:
    dx, dy = end[0] - start[0], end[1] - start[1]
    distance = math.hypot(dx, dy) or 1
    ux, uy = dx / distance, dy / distance
    # Clip to the rectangle boundary so node painting cannot hide arrowheads.
    offset = (
        min(
            NODE_WIDTH / (2 * abs(ux)) if ux else float("inf"),
            NODE_HEIGHT / (2 * abs(uy)) if uy else float("inf"),
        )
        + 4
    )
    start_point = (start[0] + ux * offset, start[1] + uy * offset)
    end_point = (end[0] - ux * offset, end[1] - uy * offset)
    draw.line((*start_point, *end_point), fill="#3c3c3c", width=3)
    head_length, half_width = 13, 7
    base = (end_point[0] - ux * head_length, end_point[1] - uy * head_length)
    perpendicular = (-uy * half_width, ux * half_width)
    draw.polygon(
        [
            end_point,
            (base[0] + perpendicular[0], base[1] + perpendicular[1]),
            (base[0] - perpendicular[0], base[1] - perpendicular[1]),
        ],
        fill="#3c3c3c",
    )
    middle_x = (start_point[0] + end_point[0]) / 2
    middle_y = (start_point[1] + end_point[1]) / 2 - 14
    text_box = draw.textbbox((0, 0), label, font=font)
    text_width, text_height = text_box[2] - text_box[0], text_box[3] - text_box[1]
    draw.rounded_rectangle(
        (
            middle_x - text_width / 2 - 4,
            middle_y - 2,
            middle_x + text_width / 2 + 4,
            middle_y + text_height + 3,
        ),
        radius=4,
        fill="#fffdf8",
    )
    draw.text((middle_x - text_width / 2, middle_y), label, fill="#333333", font=font)
