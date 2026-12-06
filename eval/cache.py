"""Content-bound evidence records shared by live collection and offline evaluation."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sketchscaffold.diff_models import DiffReport, LegacyDiffReport
from sketchscaffold.evaluation import json_sha256
from sketchscaffold.models import DirectedGraph
from sketchscaffold.wiring import WiringCheckReport

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE = ROOT / "eval" / "cached"


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CachedDiff(EvidenceModel):
    graph_sha256: str
    rendered_png_sha256: str
    renderer: str
    model: str
    provider: Literal["gemini", "nvidia"] = "gemini"
    prompt_version: str = "visual-v1"
    report: LegacyDiffReport | DiffReport


class CachedWiring(EvidenceModel):
    graph_sha256: str
    compose_sha256: str
    report: WiringCheckReport


class CachedSample(EvidenceModel):
    version: Literal[1] = 1
    sample_id: str
    provenance: Literal["live", "imported-live"]
    evidence: str
    model: str
    provider: Literal["gemini", "nvidia"] = "gemini"
    captured_at: str
    image_sha256: str
    ground_truth_sha256: str
    parsed_graph: dict | None = None
    parse_error: str | None = None
    diff: CachedDiff | None = None
    wiring: CachedWiring | None = None
    attempts: list[dict] = Field(default_factory=list)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ground_truth_hash(path: Path) -> str:
    # Git checks out CRLF on Windows and LF on CI. Bind JSON content, not newlines.
    return json_sha256(json.loads(path.read_text("utf-8")))


def dataset() -> list[dict]:
    entries = []
    for subset in ("generated", "mined"):
        entries.extend(json.loads((ROOT / "eval" / subset / "manifest.json").read_text("utf-8")))
    if len({entry["id"] for entry in entries}) != len(entries):
        raise ValueError("Duplicate evaluation sample ids")
    return entries


def check_inputs(record: CachedSample, entry: dict) -> None:
    try:
        truth_hash = ground_truth_hash(ROOT / entry["ground_truth"])
    except (ValueError, OSError):
        raise ValueError(f"Stale or mismatched cache inputs: {entry['id']}") from None
    if (
        record.sample_id != entry["id"]
        or record.image_sha256 != sha256((ROOT / entry["image"]).read_bytes())
        or record.ground_truth_sha256 != truth_hash
    ):
        raise ValueError(f"Stale or mismatched cache inputs: {entry['id']}")


def graph_hash(graph: DirectedGraph) -> str:
    return json_sha256(graph.model_dump(mode="json"))


def save_record(path: Path, record: CachedSample) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for attempt in range(5):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            # Windows antivirus/indexers may briefly lock a just-created destination.
            time.sleep(0.05 * 2**attempt)
