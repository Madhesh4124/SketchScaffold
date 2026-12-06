"""Replay the declared Gemini/MiniMax parse diagnostic without provider access."""

import json

from eval.cache import ROOT, CachedSample, check_inputs, dataset, sha256
from sketchscaffold.evaluation import aggregate_prf, json_sha256, score_graph
from sketchscaffold.models import DirectedGraph
from sketchscaffold.parser import GRAPH_RESPONSE_SCHEMA, PARSE_PROMPT, PARSE_VERSION

DIRECTORY = ROOT / "eval/comparisons/gemini-minimax"


def compare() -> dict:
    plan = json.loads((DIRECTORY / "plan.json").read_text("utf-8"))
    if (
        plan["fallback"] is not False
        or plan["parse_version"] != PARSE_VERSION
        or plan["parse_prompt_sha256"] != sha256(PARSE_PROMPT.encode())
        or plan["schema_sha256"] != json_sha256(GRAPH_RESPONSE_SCHEMA)
    ):
        raise ValueError("The declared comparison protocol changed")
    entries = {entry["id"]: entry for entry in dataset()}
    cohorts = {}
    for name, cohort in plan["cohorts"].items():
        rows, pending = [], []
        for sample in plan["samples"]:
            path = ROOT / cohort["cache_dir"] / f"{sample}.json"
            if not path.exists():
                pending.append(sample)
                continue
            record = CachedSample.model_validate_json(path.read_text("utf-8"))
            check_inputs(record, entries[sample])
            if (
                record.image_sha256 != plan["inputs"][sample]["image_sha256"]
                or record.ground_truth_sha256 != plan["inputs"][sample]["ground_truth_sha256"]
            ):
                raise ValueError(f"Frozen comparison inputs changed: {sample}")
            attempts = [a for a in record.attempts if len(a["image_sha256"]) == 1]
            if (
                record.provider != cohort["provider"]
                or record.model != cohort["model"]
                or not attempts
                or len(attempts) > 1 + plan["schema_correction_retries"]
                or attempts[0]["prompt_sha256"] != plan["parse_prompt_sha256"]
                or any(
                    a["provider"] != cohort["provider"]
                    or a["model"] != cohort["model"]
                    or a["schema_sha256"] != plan["schema_sha256"]
                    or a["image_sha256"] != [record.image_sha256]
                    for a in attempts
                )
            ):
                raise ValueError(f"Mixed provider/model or parse protocol: {name}/{sample}")
            if record.parsed_graph is None and record.parse_error != "GraphParseError":
                pending.append(sample)
                continue
            truth = DirectedGraph.model_validate_json(
                (ROOT / entries[sample]["ground_truth"]).read_text("utf-8")
            )
            graph = (
                DirectedGraph.model_validate(record.parsed_graph) if record.parsed_graph else None
            )
            rows.append(
                {
                    "id": sample,
                    "source": entries[sample]["source"],
                    "parse_valid": graph is not None,
                    "captured_at": record.captured_at,
                    "parse_attempts": len(attempts),
                    "parse": score_graph(truth, graph),
                }
            )
        cohorts[name] = {
            **cohort,
            "complete": not pending,
            "measured": len(rows),
            "planned": len(plan["samples"]),
            "pending": pending,
            "valid_parses": sum(row["parse_valid"] for row in rows),
            "scores": {
                key: aggregate_prf(row["parse"][key] for row in rows) if rows else None
                for key in ("nodes", "edges")
            },
            "by_source": {
                source: {
                    key: aggregate_prf(row["parse"][key] for row in rows if row["source"] == source)
                    for key in ("nodes", "edges")
                }
                for source in sorted({row["source"] for row in rows})
            },
            "samples": rows,
        }
    common = sorted(set.intersection(*({r["id"] for r in c["samples"]} for c in cohorts.values())))
    return {
        "purpose": plan["purpose"],
        "complete": all(c["complete"] for c in cohorts.values()),
        "plan_sha256": json_sha256(plan),
        "cohorts": cohorts,
        "common_measured": {
            "samples": common,
            "scores": {
                name: {
                    key: aggregate_prf(r["parse"][key] for r in c["samples"] if r["id"] in common)
                    if common
                    else None
                    for key in ("nodes", "edges")
                }
                for name, c in cohorts.items()
            },
        },
        "limits": plan["limits"],
    }


def main() -> None:
    result = compare()
    (DIRECTORY / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
