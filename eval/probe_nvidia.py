"""Explicit live capability checks; no probes run in ordinary tests or CI."""

import argparse
import asyncio
import json
from datetime import datetime, timezone

from dotenv import load_dotenv

from eval.cache import ROOT, sha256
from eval.collect import RecordingProvider
from sketchscaffold.models import DirectedGraph
from sketchscaffold.nvidia import NEMOTRON_MODEL, SUPPORTED_MODELS, VISION_MODELS, NvidiaProvider
from sketchscaffold.parser import GRAPH_RESPONSE_SCHEMA, PARSE_PROMPT


async def probe(model: str) -> bool:
    image = (ROOT / "eval/generated/images/generated_01.png").read_bytes()
    attempts = []
    provider = RecordingProvider(NvidiaProvider(model=model, fallback_model=""), attempts)
    text_only = model == NEMOTRON_MODEL
    prompt = (
        "Return a graph with Web API (fastapi), Session Cache (redis), and a "
        "db-connection from Web API to Session Cache. Use api and cache as ids."
        if text_only
        else PARSE_PROMPT
    )
    evidence = {
        "model": model,
        "input": "text-only" if text_only else "image",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "image_sha256": None if text_only else sha256(image),
        "purpose": "Capability smoke test, excluded from headline evaluation",
    }
    try:
        output = await provider.generate_json(
            prompt, [] if text_only else [(image, "image/png")], GRAPH_RESPONSE_SCHEMA
        )
        graph = DirectedGraph.model_validate_json(output)
        evidence.update(ok=True, graph=graph.model_dump(mode="json"))
    except Exception as exc:
        evidence.update(ok=False, error_type=type(exc).__name__, error=str(exc))
    evidence["attempts"] = attempts
    directory = ROOT / "docs/evidence/nvidia"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (model.replace("/", "--") + ".json")
    path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"{model}: {'passed' if evidence['ok'] else evidence['error']}", flush=True)
    return evidence["ok"]


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=SUPPORTED_MODELS, action="append")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    return int(
        not all(await asyncio.gather(*(probe(model) for model in args.model or VISION_MODELS)))
    )


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
