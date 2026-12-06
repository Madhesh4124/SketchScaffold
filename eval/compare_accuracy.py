"""Replay the frozen diagnostic model comparison; never calls a provider or Docker."""

import json

from eval.cache import ROOT, CachedSample, check_inputs, dataset
from sketchscaffold.evaluation import aggregate_prf, json_sha256, score_diff, score_graph
from sketchscaffold.models import DirectedGraph

DIRECTORY = ROOT / "eval/comparisons/accuracy-v3"


def compare() -> dict:
    plan = json.loads((DIRECTORY / "plan.json").read_text("utf-8"))
    baseline_report = json.loads((ROOT / "eval/results/cached.json").read_text("utf-8"))
    if json_sha256(baseline_report) != plan["baseline_report_sha256"]:
        raise ValueError("The frozen Phase 5 baseline changed")
    entries = {entry["id"]: entry for entry in dataset()}
    groups = {}
    for name, expected_model in zip(("minimax", "glm"), plan["models"]):
        rows, pending = [], []
        for sample in plan["samples"]:
            path = ROOT / "eval/cached/accuracy-v3" / name / f"{sample}.json"
            if not path.exists():
                pending.append(sample)
                continue
            record = CachedSample.model_validate_json(path.read_text("utf-8"))
            check_inputs(record, entries[sample])
            if (
                record.model != expected_model
                or record.provider != plan["provider"]
                or (
                    record.diff is not None
                    and (
                        record.diff.model != expected_model
                        or record.diff.provider != plan["provider"]
                        or record.diff.prompt_version != plan["diff_version"]
                        or record.diff.renderer != plan["renderer"]
                    )
                )
            ):
                raise ValueError(f"Mixed model/protocol in a frozen cohort: {name}/{sample}")
            truth = DirectedGraph.model_validate_json(
                (ROOT / entries[sample]["ground_truth"]).read_text("utf-8")
            )
            graph = (
                DirectedGraph.model_validate(record.parsed_graph) if record.parsed_graph else None
            )
            review_path = path.with_name(sample + ".review.json")
            review = json.loads(review_path.read_text("utf-8")) if review_path.exists() else None
            diff = score_diff(record.diff.report, review) if record.diff is not None else None
            rows.append(
                {
                    "id": sample,
                    "source": entries[sample]["source"],
                    "model": record.model,
                    "parse_valid": graph is not None,
                    "parse": score_graph(truth, graph),
                    "diff_recorded": record.diff is not None,
                    "diff": diff,
                }
            )
        baseline = [
            row for row in baseline_report["samples"] if row["id"] in {r["id"] for r in rows}
        ]
        groups[name] = {
            "complete": not pending
            and all(
                not row["parse_valid"]
                or (
                    row["diff"] is not None
                    and row["diff"].get("raw_unreviewed", row["diff"]["unreviewed"]) == 0
                )
                for row in rows
            ),
            "parse_complete": not pending,
            "measured": len(rows),
            "planned": len(plan["samples"]),
            "pending": pending,
            "new": {
                key: aggregate_prf(row["parse"][key] for row in rows) if rows else None
                for key in ("nodes", "edges")
            },
            "baseline_same_samples": {
                key: aggregate_prf(row["parse"][key] for row in baseline) if rows else None
                for key in ("nodes", "edges")
            },
            "samples": rows,
        }
        groups[name]["by_source"] = {
            source: {
                "samples": len(group),
                "new": {
                    key: aggregate_prf(row["parse"][key] for row in group)
                    for key in ("nodes", "edges")
                },
                "baseline_same_samples": {
                    key: aggregate_prf(
                        row["parse"][key]
                        for row in baseline
                        if row["id"] in {item["id"] for item in group}
                    )
                    for key in ("nodes", "edges")
                },
            }
            for source in sorted({row["source"] for row in rows})
            for group in [[row for row in rows if row["source"] == source]]
        }
        diffs = [row["diff"] for row in rows if row["diff"] is not None]
        judged = sum(item["judged"] for item in diffs)
        real = sum(item["real_errors"] for item in diffs)
        raw_judged = sum(item.get("raw_judged", item["judged"]) for item in diffs)
        raw_real = sum(item.get("raw_real_errors", item["real_errors"]) for item in diffs)
        groups[name]["diff"] = {
            "flagged": sum(item["flagged"] for item in diffs),
            "judged": judged,
            "real_errors": real,
            "precision": real / judged if judged else None,
            "raw_flagged": sum(item.get("raw_flagged", item["flagged"]) for item in diffs),
            "raw_judged": raw_judged,
            "raw_real_errors": raw_real,
            "raw_precision": raw_real / raw_judged if raw_judged else None,
            "suppressed": sum(item.get("suppressed", 0) for item in diffs),
            "suppressed_real_errors": sum(item.get("suppressed_real_errors", 0) for item in diffs),
        }
    common_ids = sorted(
        set.intersection(*({row["id"] for row in g["samples"]} for g in groups.values()))
    )
    return {
        "purpose": plan["purpose"],
        "complete": all(g["complete"] for g in groups.values()),
        "selection": plan["selection"],
        "cohorts": groups,
        "common_measured_parses": {
            "samples": common_ids,
            "count": len(common_ids),
            "models": {
                name: {
                    key: aggregate_prf(
                        row["parse"][key] for row in group["samples"] if row["id"] in common_ids
                    )
                    if common_ids
                    else None
                    for key in ("nodes", "edges")
                }
                for name, group in groups.items()
            },
        },
        "warning": "Diagnostic subset selected for known failures; not a holdout. Baseline models "
        "and prompts differ. Missing samples are unmeasured, not successes.",
    }


def main():
    result = compare()
    (DIRECTORY / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
