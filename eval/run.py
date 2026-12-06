"""Evaluate recorded VLM outputs without contacting providers or running Docker."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.cache import DEFAULT_CACHE, ROOT, CachedSample, check_inputs, dataset, graph_hash, sha256
from sketchscaffold.compose import generate_compose, validate_compose_yaml
from sketchscaffold.diff import DIFF_VERSION
from sketchscaffold.evaluation import aggregate_prf, score_diff, score_graph
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import SUPPORTED_RENDER_VERSIONS


def evaluate(cache_dir: Path = DEFAULT_CACHE) -> dict:
    entries = dataset()
    rows, missing = [], []
    for entry in entries:
        path = cache_dir / f"{entry['id']}.json"
        if not path.exists():
            missing.append(entry["id"])
            continue
        record = CachedSample.model_validate_json(path.read_text("utf-8"))
        check_inputs(record, entry)
        truth = DirectedGraph.model_validate_json((ROOT / entry["ground_truth"]).read_text("utf-8"))
        graph = None
        errors = []
        if record.parsed_graph is not None:
            try:
                graph = DirectedGraph.model_validate(record.parsed_graph)
            except ValueError:
                errors.append("Cached parser output rejected by graph schema")
        else:
            errors.append(record.parse_error or "No parser output recorded")
        rejected = (
            record.parsed_graph is None
            and record.parse_error == "GraphParseError"
            and bool(record.attempts)
        )
        row = {
            "id": entry["id"],
            "source": entry["source"],
            "parse_provider": record.provider,
            "parse_model": record.model,
            "diff_provider": record.diff.provider if record.diff else None,
            "diff_model": record.diff.model if record.diff else None,
            "diff_prompt_version": record.diff.prompt_version if record.diff else None,
            "parse": score_graph(truth, graph),
            "parse_valid": graph is not None,
            "parse_rejected": rejected,
            "compose_valid": None,
            "generation_failed": False,
            "diff": None,
            "wiring_passed": None,
            "errors": errors,
        }
        if graph is not None:
            try:
                artifacts = generate_compose(graph)
            except ValueError:
                artifacts = None
                row["generation_failed"] = True
                errors.append("Compose generation failed closed without producing a document")
            if artifacts is not None:
                try:
                    validate_compose_yaml(artifacts.compose_yaml)
                    row["compose_valid"] = True
                except ValueError:
                    row["compose_valid"] = False
                    errors.append("Generated Compose failed allowlist validation")
            digest = graph_hash(graph)
            if record.diff is not None:
                if (
                    record.diff.graph_sha256 != digest
                    or record.diff.renderer not in SUPPORTED_RENDER_VERSIONS
                ):
                    raise ValueError(f"Stale diff evidence: {entry['id']}")
                rendered_path = cache_dir / f"{entry['id']}.rendered.png"
                if (
                    not rendered_path.exists()
                    or sha256(rendered_path.read_bytes()) != record.diff.rendered_png_sha256
                ):
                    raise ValueError(f"Missing or mismatched diff rendering: {entry['id']}")
                review_path = cache_dir / f"{entry['id']}.review.json"
                review = (
                    json.loads(review_path.read_text("utf-8")) if review_path.exists() else None
                )
                row["diff"] = score_diff(record.diff.report, review)
            if record.wiring is not None:
                if (
                    record.wiring.graph_sha256 != digest
                    or artifacts is None
                    or record.wiring.compose_sha256
                    != sha256(artifacts.compose_yaml.encode("utf-8"))
                ):
                    raise ValueError(f"Stale wiring evidence: {entry['id']}")
                report = record.wiring.report
                expected = {(e.source, e.target, e.type) for e in graph.edges}
                observed = {(e.source, e.target, e.type) for e in report.edges}
                row["wiring_passed"] = (
                    report.status == "Compose wiring validated"
                    and len(report.edges) == len(expected)
                    and expected == observed
                    and all(e.ok for e in report.edges)
                    and 0 <= report.duration_seconds <= 30
                )
        rows.append(row)
    diffs = [row["diff"] for row in rows if row["diff"] is not None]
    judged = sum(item["judged"] for item in diffs)
    real = sum(item["real_errors"] for item in diffs)
    flagged = sum(item["flagged"] for item in diffs)
    wiring = [row["wiring_passed"] for row in rows if row["wiring_passed"] is not None]
    compose = [row["compose_valid"] for row in rows if row["compose_valid"] is not None]
    model_groups = {}
    for row in rows:
        name = f"{row['parse_provider']}/{row['parse_model']}"
        model_groups.setdefault(name, []).append(row)
    complete = (
        bool(rows)
        and not missing
        and all(
            row["parse_rejected"]
            or (
                row["parse_valid"]
                and row["compose_valid"]
                and row["diff"] is not None
                and row["diff"].get("raw_unreviewed", row["diff"]["unreviewed"]) == 0
                and row["wiring_passed"] is not None
            )
            for row in rows
        )
    )
    result = {
        "mode": "cached-only",
        "complete": complete,
        "coverage": {"dataset": len(entries), "cached": len(rows), "missing": missing},
        "parse": {
            key: aggregate_prf(row["parse"][key] for row in rows) if rows else None
            for key in ("nodes", "edges")
        },
        "by_parse_model": {
            name: {
                "samples": len(group),
                **{
                    key: aggregate_prf(row["parse"][key] for row in group)
                    for key in ("nodes", "edges")
                },
            }
            for name, group in sorted(model_groups.items())
        },
        "by_source": {
            source: {
                "samples": len(group),
                **{
                    key: aggregate_prf(row["parse"][key] for row in group)
                    for key in ("nodes", "edges")
                },
            }
            for source in sorted({row["source"] for row in rows})
            for group in [[row for row in rows if row["source"] == source]]
        },
        "diff": {
            "samples": len(diffs),
            "flagged": flagged,
            "judged": judged,
            "real_errors": real,
            "unreviewed": flagged - judged,
            "precision": real / judged if judged else None,
        },
        "wiring": {
            "measured": len(wiring),
            "passed": sum(wiring),
            "pass_rate": sum(wiring) / len(wiring) if wiring else None,
        },
        "safety": {
            "generated": len(compose),
            "validated": sum(compose),
            "violations": len(compose) - sum(compose),
            "rate": sum(compose) / len(compose) if compose else None,
            "rejected_parses": sum(not row["parse_valid"] for row in rows),
            "generation_failures": sum(row["generation_failed"] for row in rows),
        },
        "samples": rows,
    }
    if any("raw_flagged" in item for item in diffs):
        raw_judged = sum(item.get("raw_judged", item["judged"]) for item in diffs)
        raw_real = sum(item.get("raw_real_errors", item["real_errors"]) for item in diffs)
        result["diff_audit"] = {
            "raw_flagged": sum(item.get("raw_flagged", item["flagged"]) for item in diffs),
            "raw_judged": raw_judged,
            "raw_real_errors": raw_real,
            "raw_precision": raw_real / raw_judged if raw_judged else None,
            "suppressed": sum(item.get("suppressed", 0) for item in diffs),
            "suppressed_real_errors": sum(item.get("suppressed_real_errors", 0) for item in diffs),
        }
    return result


def markdown_report(report: dict) -> str:
    def percent(value):
        return "unmeasured" if value is None else f"{value:.1%}"

    coverage = report["coverage"]
    lines = [
        "# Cached evaluation",
        "",
        f"Coverage: {coverage['cached']}/{coverage['dataset']} sketches. "
        f"Complete: {str(report['complete']).lower()}. No API calls or Docker execution.",
        "",
        "| Metric | Result | Denominator |",
        "|---|---|---|",
    ]
    for key in ("nodes", "edges"):
        score = report["parse"][key]
        lines.append(
            f"| {key.title()} micro F1 | {percent(score['f1'] if score else None)} "
            f"| {coverage['cached']} cached sketches |"
        )
    lines.extend(
        [
            f"| Diff precision | {percent(report['diff']['precision'])} "
            f"| {report['diff']['judged']}/{report['diff']['flagged']} claims adjudicated |",
            f"| Compose wiring pass rate | {percent(report['wiring']['pass_rate'])} "
            f"| {report['wiring']['measured']} recorded local runs |",
            f"| Compose schema safety | {percent(report['safety']['rate'])} "
            f"| {report['safety']['generated']} generated documents |",
            "",
            "F1 covers recorded samples only. Missing samples are unmeasured. Invalid recorded "
            "parses receive zero true positives. No-claim diff precision is undefined. "
            "Synthetic fault-injection checks are excluded from these headline metrics.",
            "",
            "A rejected model response is a measured parse failure, never an executed stack. "
            "Completeness measures coverage, not perfect accuracy. Claims are adjudicated "
            "against source images/ground truth; reviewer identities are recorded in review files.",
            "",
            "| Subset | Sketches | Node F1 | Edge F1 |",
            "|---|---|---|---|",
        ]
    )
    for source, group in report["by_source"].items():
        lines.append(
            f"| {source} | {group['samples']} | {percent(group['nodes']['f1'])} "
            f"| {percent(group['edges']['f1'])} |"
        )
    lines.extend(
        [
            "",
            "| Sample | Parse model | Diff model | Node F1 | Edge F1 | Diff claims | Wiring |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for row in report["samples"]:
        diff = row["diff"]
        wiring = "not run (rejected parse)" if row["parse_rejected"] else row["wiring_passed"]
        lines.append(
            f"| {row['id']} | {row['parse_provider']}/{row['parse_model']} "
            f"| {row['diff_provider']}/{row['diff_model']} "
            f"| {percent(row['parse']['nodes']['f1'])} "
            f"| {percent(row['parse']['edges']['f1'])} "
            f"| {diff['flagged'] if diff else 'unmeasured'} | {wiring} |"
        )
    if "diff_audit" in report:
        audit = report["diff_audit"]
        lines.extend(
            [
                "",
                "## Structured-claim audit",
                "",
                f"Raw precision: {percent(audit['raw_precision'])} across "
                f"{audit['raw_judged']}/{audit['raw_flagged']} adjudicated raw flags. "
                f"Suppressed: {audit['suppressed']}; adjudicated real errors suppressed: "
                f"{audit['suppressed_real_errors']}.",
                "Zero retained claims have undefined precision. Graph consistency does not prove "
                "that the source image was read correctly. Suppressed claims remain reviewable.",
            ]
        )
    lines.extend(["", "Missing samples: " + (", ".join(coverage["missing"]) or "none"), ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--output", type=Path, default=ROOT / "eval/results/cached.json")
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--require-current-diff", action="store_true")
    parser.add_argument("--require-diff-version", help="Pin replay to a frozen benchmark prompt")
    parser.add_argument(
        "--require-wiring-pass",
        action="store_true",
        help="Also fail for recorded wiring failures; completeness measures coverage",
    )
    parser.add_argument("--check-report", type=Path, help="Fail if recorded metrics change")
    args = parser.parse_args()
    expected = json.loads(args.check_report.read_text("utf-8")) if args.check_report else None
    report = evaluate(args.cache_dir)
    if not args.check_report or args.output.resolve() != args.check_report.resolve():
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        args.output.with_suffix(".md").write_text(markdown_report(report), encoding="utf-8")
    print(markdown_report(report))
    failed = (
        report["safety"]["violations"]
        or report["safety"]["generation_failures"]
        or any(row["errors"] and not row["parse_rejected"] for row in report["samples"])
    )
    if args.require_wiring_pass:
        failed = failed or any(row["wiring_passed"] is False for row in report["samples"])
    if args.require_current_diff or args.require_diff_version:
        required = args.require_diff_version or DIFF_VERSION
        failed = failed or any(
            row["parse_valid"] and row["diff_prompt_version"] != required
            for row in report["samples"]
        )
    if args.check_report:
        failed = failed or expected != report
    return int(bool(failed) or (args.require_complete and not report["complete"]))


if __name__ == "__main__":
    raise SystemExit(main())
