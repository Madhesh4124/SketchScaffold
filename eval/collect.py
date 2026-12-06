"""Explicit, resumable live collection. Never imported or executed by CI."""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from eval.cache import (
    DEFAULT_CACHE,
    ROOT,
    CachedDiff,
    CachedSample,
    CachedWiring,
    check_inputs,
    dataset,
    graph_hash,
    ground_truth_hash,
    save_record,
    sha256,
)
from sketchscaffold.compose import generate_compose
from sketchscaffold.diff import DIFF_VERSION, RoundTripDiffError, get_round_trip_diff
from sketchscaffold.evaluation import diff_claims, json_sha256
from sketchscaffold.llm import JsonProvider, create_provider
from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import PARSE_VERSION, GraphParseError, parse_sketch_image
from sketchscaffold.quota import RequestBudgetError
from sketchscaffold.render import RENDER_VERSION
from sketchscaffold.wiring import run_wiring_checks


class RecordingProvider:
    """Retain raw JSON responses and the actual model, including a fallback."""

    def __init__(self, provider: JsonProvider, attempts: list[dict], wait_for_quota=False) -> None:
        self.provider = provider
        self.attempts = attempts
        self.last_images = []
        self.wait_for_quota = wait_for_quota

    async def generate_json(self, prompt, images, schema):
        while True:
            try:
                output = await self.provider.generate_json(prompt, images, schema)
                break
            except RequestBudgetError as exc:
                if not self.wait_for_quota or exc.retry_after is None:
                    raise
                print("Waiting for the local minute budget; no request sent.", flush=True)
                await asyncio.sleep(min(60, exc.retry_after))
        self.last_images = list(images)
        self.attempts.append(
            {
                "model": self.provider.last_model,
                "provider": getattr(self.provider, "last_provider", "gemini"),
                "response": output,
                "image_sha256": [sha256(data) for data, _ in images],
                "schema_sha256": json_sha256(schema),
                "prompt_sha256": sha256(prompt.encode("utf-8")),
            }
        )
        return output


def write_review_template(path: Path, report) -> None:
    if path.exists():
        return
    template = {
        "diff_sha256": json_sha256(report.model_dump(mode="json")),
        "reviewer": "",
        "verdicts": [
            {**claim, "real_error": None, "note": ""}
            for claim in diff_claims(report, include_discarded=True)
        ],
    }
    path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")


async def collect(entry: dict, args) -> None:
    path = args.cache_dir / f"{entry['id']}.json"
    image = (ROOT / entry["image"]).read_bytes()
    if path.exists():
        record = CachedSample.model_validate_json(path.read_text("utf-8"))
        check_inputs(record, entry)
    else:
        record = CachedSample(
            sample_id=entry["id"],
            provenance="live",
            evidence="eval.collect",
            model=args.model or "environment default",
            captured_at=datetime.now(timezone.utc).isoformat(),
            image_sha256=sha256(image),
            ground_truth_sha256=ground_truth_hash(ROOT / entry["ground_truth"]),
        )
    provider = None
    if getattr(args, "refresh_diff", False) and record.parsed_graph is None and record.parse_error:
        print(f"{entry['id']}: preserving rejected parse; no downstream diff", flush=True)
        return
    refresh_diff = getattr(args, "refresh_diff", False) and (
        record.diff is not None and record.diff.prompt_version != DIFF_VERSION
    )
    try:
        if record.parsed_graph is None:
            provider = RecordingProvider(
                create_provider(
                    getattr(args, "provider", None),
                    args.model,
                    allow_fallback=not getattr(args, "no_fallback", False),
                ),
                record.attempts,
                wait_for_quota=getattr(args, "wait_for_quota", False),
            )
        if record.parsed_graph is None:
            graph = await parse_sketch_image(image, provider=provider)
            record.parsed_graph = graph.model_dump(mode="json")
            record.parse_error = None
            record.model = provider.provider.last_model
            record.provider = getattr(provider.provider, "last_provider", "gemini")
            save_record(path, record)
        graph = DirectedGraph.model_validate(record.parsed_graph)
        if getattr(args, "parse_only", False):
            print(f"{entry['id']}: cached parse; downstream stages not requested", flush=True)
            return
        if record.diff is None or refresh_diff:
            provider = RecordingProvider(
                create_provider(
                    getattr(args, "diff_provider", None) or getattr(args, "provider", None),
                    getattr(args, "diff_model", None) or args.model,
                    task="diff",
                    allow_fallback=not getattr(args, "no_fallback", False),
                ),
                record.attempts,
                wait_for_quota=getattr(args, "wait_for_quota", False),
            )
            report = await get_round_trip_diff(image, graph, provider=provider)
            if record.diff is not None:
                previous = record.diff.model_dump(mode="json")
                digest = json_sha256(previous)[:12]
                archive = args.cache_dir / f"{entry['id']}.diff-{digest}.json"
                archive.write_text(json.dumps(previous, indent=2) + "\n", encoding="utf-8")
                previous_render = args.cache_dir / f"{entry['id']}.rendered.png"
                if previous_render.exists():
                    (args.cache_dir / f"{entry['id']}.diff-{digest}.rendered.png").write_bytes(
                        previous_render.read_bytes()
                    )
                for suffix in ("review.json", "review.template.json"):
                    review_file = args.cache_dir / f"{entry['id']}.{suffix}"
                    if review_file.exists():
                        review_file.replace(args.cache_dir / f"{entry['id']}.{digest}.{suffix}")
            rendered = provider.last_images[1][0]
            args.cache_dir.mkdir(parents=True, exist_ok=True)
            (args.cache_dir / f"{entry['id']}.rendered.png").write_bytes(rendered)
            record.diff = CachedDiff(
                graph_sha256=graph_hash(graph),
                rendered_png_sha256=sha256(rendered),
                renderer=RENDER_VERSION,
                model=provider.provider.last_model,
                provider=getattr(provider.provider, "last_provider", "gemini"),
                prompt_version=DIFF_VERSION,
                report=report,
            )
            save_record(path, record)
        review_path = args.cache_dir / f"{entry['id']}.review.json"
        # Templates are written separately so an unfinished review does not masquerade as judged.
        if diff_claims(record.diff.report, include_discarded=True):
            write_review_template(review_path.with_suffix(".template.json"), record.diff.report)
        if args.wiring and record.wiring is not None and getattr(args, "retry_wiring", False):
            previous = record.wiring.model_dump(mode="json")
            archive = args.cache_dir / (f"{entry['id']}.wiring-{json_sha256(previous)[:12]}.json")
            archive.write_text(json.dumps(previous, indent=2) + "\n", encoding="utf-8")
            record.wiring = None
        if args.wiring and record.wiring is None:
            with tempfile.TemporaryDirectory(prefix="sketchscaffold-eval-") as temp:
                directory = Path(temp)
                compose = generate_compose(graph, directory)
                wiring = await asyncio.to_thread(run_wiring_checks, graph, directory)
            record.wiring = CachedWiring(
                graph_sha256=graph_hash(graph),
                compose_sha256=sha256(compose.compose_yaml.encode()),
                report=wiring,
            )
            save_record(path, record)
    except Exception as exc:
        if provider is not None and record.attempts:
            if record.parsed_graph is None:
                record.model = provider.provider.last_model
                record.provider = getattr(provider.provider, "last_provider", "gemini")
        if record.parsed_graph is None:
            record.parse_error = type(exc).__name__
        # A transport/quota failure without model output is unmeasured, not a bad parse.
        if record.parsed_graph is not None or record.attempts:
            save_record(path, record)
        raise
    print(f"{entry['id']}: cached parse/diff; wiring recorded={record.wiring is not None}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="append", help="Repeat for multiple sample ids")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--model", help="Provider model; shares the existing persistent quota")
    parser.add_argument("--provider", choices=["auto", "gemini", "nvidia"], default=None)
    parser.add_argument("--diff-provider", choices=["auto", "gemini", "nvidia"])
    parser.add_argument("--diff-model")
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Keep model comparisons single-model; record failures without fallback",
    )
    parser.add_argument(
        "--parse-only",
        action="store_true",
        help="Collect graph outcomes without diff or Docker calls",
    )
    parser.add_argument("--workers", type=int, choices=[1, 2], default=1)
    parser.add_argument(
        "--batch-pause",
        type=float,
        default=0,
        help="Pause 0-60 seconds between settled sample batches",
    )
    parser.add_argument(
        "--refresh-diff",
        action="store_true",
        help="Archive old diff/reviews and use the current prompt; reuse parse/wiring",
    )
    parser.add_argument(
        "--wait-for-quota",
        action="store_true",
        help="Wait for local minute capacity; never wait out a daily cap or HTTP 429",
    )
    parser.add_argument(
        "--continue-on-model-error",
        action="store_true",
        help="Keep rejected model outputs and proceed to the next sample",
    )
    parser.add_argument("--wiring", action="store_true", help="Also execute local Docker checks")
    parser.add_argument(
        "--retry-wiring",
        action="store_true",
        help="Archive the prior wiring result and rerun; requires --wiring",
    )
    args = parser.parse_args()
    if args.parse_only and (args.wiring or args.retry_wiring or args.refresh_diff):
        parser.error("--parse-only cannot be combined with wiring or diff refresh")
    if not 0 <= args.batch_pause <= 60:
        parser.error("--batch-pause must be between 0 and 60 seconds")
    if args.retry_wiring and not args.wiring:
        parser.error("--retry-wiring requires --wiring")
    load_dotenv(ROOT / ".env")
    entries = dataset()
    known = {entry["id"] for entry in entries}
    if args.sample and set(args.sample) - known:
        parser.error("Unknown sample id")
    selected = [entry for entry in entries if not args.sample or entry["id"] in args.sample]
    model_failures = 0
    for start in range(0, len(selected), args.workers):
        try:
            # Wait for this bounded batch before starting more calls. Each sample owns its client.
            results = await asyncio.gather(
                *(collect(entry, args) for entry in selected[start : start + args.workers]),
                return_exceptions=True,
            )
            failures = [result for result in results if isinstance(result, Exception)]
            if args.continue_on_model_error:
                model_errors = [
                    exc
                    for exc in failures
                    if isinstance(exc, (GraphParseError, RoundTripDiffError))
                ]
                model_failures += len(model_errors)
                for error in model_errors:
                    print(f"Recorded model failure: {type(error).__name__}", flush=True)
                failures = [exc for exc in failures if exc not in model_errors]
            if failures:
                raise failures[0]
        except Exception as exc:
            # Stop on quota/provider errors; completed stages remain available to replay.
            print(f"Stopped collection: {type(exc).__name__}: {exc}", flush=True)
            args.cache_dir.mkdir(parents=True, exist_ok=True)
            failure_path = args.cache_dir / "collection-error.json"
            failure_path.write_text(
                json.dumps(
                    {
                        "recorded_at": datetime.now(timezone.utc).isoformat(),
                        "error_type": type(exc).__name__,
                        "message": str(exc),
                        "status_code": getattr(exc, "status_code", None),
                        "provider": args.provider,
                        "model": args.model,
                        "parse_version": PARSE_VERSION,
                        "diff_version": DIFF_VERSION,
                        "batch": [entry["id"] for entry in selected[start : start + args.workers]],
                        "automatic_retry": False,
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            return 1
        if args.batch_pause and start + args.workers < len(selected):
            print("Pacing the next sample batch; no request sent.", flush=True)
            await asyncio.sleep(args.batch_pause)
    return int(model_failures > 0)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
