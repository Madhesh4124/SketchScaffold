"""Package four public frozen examples for zero-call, installed-wheel demos."""

import json
import shutil

from eval.cache import ROOT, CachedSample, check_inputs, dataset
from sketchscaffold.web import EXAMPLES, HERE

TITLES = {
    "generated_01": "API + session cache",
    "generated_02": "Worker + database",
    "generated_03": "A connected service mesh",
    "generated_15": "When the model misses an arrow",
}


def main() -> None:
    entries = {entry["id"]: entry for entry in dataset()}
    for sample in EXAMPLES:
        path = ROOT / "eval/cached" / f"{sample}.json"
        record = CachedSample.model_validate_json(path.read_text("utf-8"))
        check_inputs(record, entries[sample])
        graph = record.parsed_graph
        if graph is None or record.diff is None:
            raise ValueError(f"Example requires a recorded graph and diff: {sample}")
        directory = HERE / "demo_examples" / sample
        directory.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / entries[sample]["image"], directory / "original.png")
        shutil.copyfile(path.with_suffix(".rendered.png"), directory / "rendered.png")
        payload = {
            "listing": {
                "id": sample,
                "title": TITLES[sample],
                "description": (
                    f"{len(graph['nodes'])} services · {len(graph['edges'])} "
                    + ("connection" if len(graph["edges"]) == 1 else "connections")
                ),
            },
            "graph": graph,
            "provenance": "cached",
            "provider": record.provider,
            "model": record.model,
            "captured_at": record.captured_at,
            "rendered_url": f"/examples/{sample}/rendered.png",
            "diff": record.diff.report.model_dump(mode="json"),
            "diff_model": record.diff.model,
            "source": "Public project-generated example; frozen Phase 5 model output",
        }
        (directory / "record.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    print(f"Packaged {len(EXAMPLES)} zero-call examples")


if __name__ == "__main__":
    main()
