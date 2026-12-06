"""Replay a controlled missed-node/reversed-arrow experiment; live only with --live."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from eval.cache import ROOT, graph_hash, sha256
from eval.collect import RecordingProvider
from sketchscaffold.diff import get_round_trip_diff
from sketchscaffold.diff_models import parse_diff_report
from sketchscaffold.evaluation import score_diff, score_graph
from sketchscaffold.llm import create_provider
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import (
    RENDER_VERSION,
    SUPPORTED_RENDER_VERSIONS,
    graph_to_dot,
    render_graph_png,
)

DIRECTORY = ROOT / "docs/evidence/phase5"


def injected_graph(truth: DirectedGraph) -> DirectedGraph:
    payload = truth.model_dump(mode="json")
    omitted = next(node.id for node in truth.nodes if node.kind != "fastapi")
    payload["nodes"] = [node for node in payload["nodes"] if node["id"] != omitted]
    payload["edges"] = [
        edge for edge in payload["edges"] if edge["target"] != omitted and edge["source"] != omitted
    ]
    edge = next(edge for edge in payload["edges"] if edge["type"] == "http-call")
    edge["source"], edge["target"] = edge["target"], edge["source"]
    return DirectedGraph.model_validate(payload)


def replay(directory: Path = DIRECTORY) -> dict:
    evidence = json.loads((directory / "controlled-diff.json").read_text("utf-8"))
    truth = DirectedGraph.model_validate_json(
        (ROOT / f"eval/generated/ground_truth/{evidence['source']}.json").read_text("utf-8")
    )
    graph = DirectedGraph.model_validate_json(
        (directory / "injected-graph.json").read_text("utf-8")
    )
    if (
        graph != injected_graph(truth)
        or evidence["graph_sha256"] != graph_hash(graph)
        or evidence["image_sha256"]
        != sha256((ROOT / f"eval/generated/images/{evidence['source']}.png").read_bytes())
        or evidence["rendered_png_sha256"]
        != sha256((directory / "injected-render.png").read_bytes())
        or evidence["renderer"] not in SUPPORTED_RENDER_VERSIONS
    ):
        raise ValueError("Controlled experiment evidence is stale or mismatched")
    review = json.loads((directory / "controlled-review.json").read_text("utf-8"))
    return {
        "purpose": evidence["purpose"],
        "source": evidence["source"],
        "injected_graph_scores": score_graph(truth, graph),
        "diff": score_diff(parse_diff_report(evidence["report"]), review),
        "missed_known_errors": review["missed_known_errors"],
    }


async def collect_live(model: str, provider: str, source: str, directory: Path) -> None:
    path = directory / "controlled-diff.json"
    if path.exists():
        raise ValueError("Evidence already exists; archive it before requesting a new live run")
    load_dotenv(ROOT / ".env")
    truth = DirectedGraph.model_validate_json(
        (ROOT / f"eval/generated/ground_truth/{source}.json").read_text("utf-8")
    )
    graph = injected_graph(truth)
    original = (ROOT / f"eval/generated/images/{source}.png").read_bytes()
    rendered = render_graph_png(graph)
    attempts = []
    recorder = RecordingProvider(
        create_provider(provider, model, allow_fallback=False), attempts, wait_for_quota=True
    )
    try:
        report = await get_round_trip_diff(original, graph, provider=recorder)
    except Exception as exc:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        (directory / f"failed-attempt-{stamp}.json").write_text(
            json.dumps(
                {
                    "source": source,
                    "model": model,
                    "provider": provider,
                    "image_sha256": sha256(original),
                    "graph_sha256": graph_hash(graph),
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "attempts": attempts,
                    "quality_score": None,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        raise
    evidence = {
        "purpose": "Controlled fault injection; excluded from headline parser evaluation",
        "source": source,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "image_sha256": sha256(original),
        "graph_sha256": graph_hash(graph),
        "renderer": RENDER_VERSION,
        "rendered_png_sha256": sha256(rendered),
        "model": recorder.provider.last_model,
        "report": report.model_dump(mode="json"),
        "injected_graph_scores": score_graph(truth, graph),
        "attempts": attempts,
    }
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "injected-graph.json").write_text(
        graph.model_dump_json(indent=2), encoding="utf-8"
    )
    (directory / "injected-render.png").write_bytes(rendered)
    (directory / "corrected-render.png").write_bytes(render_graph_png(truth))
    (directory / "injected-graph.dot").write_text(graph_to_dot(graph), encoding="utf-8")
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--provider", choices=["gemini", "nvidia", "auto"], default="gemini")
    parser.add_argument(
        "--source", choices=["generated_02", "generated_03"], default="generated_03"
    )
    parser.add_argument("--directory", type=Path, default=DIRECTORY)
    args = parser.parse_args()
    if args.live:
        try:
            asyncio.run(collect_live(args.model, args.provider, args.source, args.directory))
        except Exception as exc:
            print(f"Controlled check failed: {type(exc).__name__}: {exc}")
            return 1
        print("Live evidence saved. Adjudicate controlled-review.json before replaying.")
    else:
        report = replay(args.directory)
        (args.directory / "controlled-results.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
