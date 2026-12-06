"""Behavioral checks for matching, honest denominators, and stale-cache rejection."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from eval import cache, run
from eval.cache import (
    CachedDiff,
    CachedSample,
    CachedWiring,
    graph_hash,
    ground_truth_hash,
    save_record,
    sha256,
)

from sketchscaffold.compose import generate_compose
from sketchscaffold.diff_models import LegacyDiffReport as DiffReport
from sketchscaffold.evaluation import json_sha256, score_diff, score_graph
from sketchscaffold.models import DirectedGraph
from sketchscaffold.render import RENDER_VERSION
from sketchscaffold.wiring import WiringCheckReport


@pytest.fixture
def graph():
    return DirectedGraph.model_validate(
        {
            "nodes": [
                {"id": "api", "label": "Web API", "kind": "fastapi"},
                {"id": "worker", "label": "Worker", "kind": "fastapi"},
                {"id": "cache", "label": "Session Cache", "kind": "redis"},
            ],
            "edges": [
                {"source": "api", "target": "worker", "type": "http-call"},
                {"source": "worker", "target": "cache", "type": "db-connection"},
            ],
        }
    )


def test_parser_ids_and_kind_metadata_do_not_change_graph_score(graph):
    payload = graph.model_dump(mode="json")
    payload["nodes"][0].update(id="web-api", label=" WEB api [fastapi] ")
    payload["edges"][0]["source"] = "web-api"
    score = score_graph(graph, DirectedGraph.model_validate(payload))
    assert score["nodes"]["f1"] == score["edges"]["f1"] == 1


def test_missing_node_and_incident_edge_reduce_recall(graph):
    payload = graph.model_dump(mode="json")
    payload["nodes"].pop()
    payload["edges"].pop()
    score = score_graph(graph, DirectedGraph.model_validate(payload))
    assert score["nodes"]["fn"] == score["edges"]["fn"] == 1
    assert score["nodes"]["f1"] == 0.8


@pytest.mark.parametrize("change", ["reverse", "type"])
def test_reversed_or_mistyped_arrow_is_false_positive_and_false_negative(graph, change):
    payload = graph.model_dump(mode="json")
    edge = payload["edges"][0]
    if change == "reverse":
        edge["source"], edge["target"] = edge["target"], edge["source"]
    else:
        edge["type"] = "tcp-dep"
    score = score_graph(graph, DirectedGraph.model_validate(payload))
    assert score["nodes"]["f1"] == 1
    assert score["edges"]["tp"] == score["edges"]["fp"] == score["edges"]["fn"] == 1


def test_duplicate_labels_match_one_to_one_without_inflating_edges(graph):
    payload = graph.model_dump(mode="json")
    payload["nodes"][1]["label"] = "Web API"
    payload["nodes"][0]["id"] = "duplicate"
    payload["edges"][0]["source"] = "duplicate"
    score = score_graph(graph, DirectedGraph.model_validate(payload))
    assert score["nodes"]["tp"] == 2
    assert score["nodes"]["fp"] == score["nodes"]["fn"] == 1
    assert score["edges"]["tp"] == 0


def test_invalid_parse_receives_false_negatives(graph):
    score = score_graph(graph, None)
    assert score["nodes"]["fn"] == 3
    assert score["edges"]["fn"] == 2
    assert score["nodes"]["f1"] == score["edges"]["f1"] == 0


def diff_report():
    return DiffReport(
        missed_nodes=["Cache missing"],
        extra_nodes=[],
        misread_arrows=[],
        uncertain_observations=["Maybe an arrow"],
        summary="One definite claim",
    )


def structured_report():
    return json.dumps(
        {
            "schema_version": "structured-v1",
            "missed_nodes": [
                {
                    "node_id": None,
                    "label": "Unseen",
                    "kind": "redis",
                    "evidence": "A separate service in the original",
                }
            ],
            "extra_nodes": [],
            "misread_arrows": [],
            "uncertain_observations": [],
            "summary": "One possible missing node",
        }
    )


def review(report, decision=True):
    return {
        "diff_sha256": json_sha256(report.model_dump(mode="json")),
        "reviewer": "Test reviewer",
        "verdicts": [
            {
                "category": "missed_nodes",
                "index": 0,
                "text": "Cache missing",
                "real_error": decision,
                "note": "Compared original with graph",
            }
        ],
    }


def test_diff_precision_uses_reviewed_claims_and_excludes_uncertainty():
    report = diff_report()
    assert score_diff(report, None)["precision"] is None
    assert score_diff(report, review(report))["precision"] == 1
    assert score_diff(report, review(report, False))["precision"] == 0
    assert score_diff(report, review(report, None))["unreviewed"] == 1


@pytest.mark.parametrize("mutation", ["hash", "text", "duplicate", "decision", "note"])
def test_diff_adjudication_rejects_stale_or_invalid_reviews(mutation):
    report = diff_report()
    annotation = review(report)
    if mutation == "hash":
        annotation["diff_sha256"] = "stale"
    elif mutation == "text":
        annotation["verdicts"][0]["text"] = "Another claim"
    elif mutation == "duplicate":
        annotation["verdicts"] *= 2
    elif mutation == "decision":
        annotation["verdicts"][0]["real_error"] = "true"
    else:
        annotation["verdicts"][0]["note"] = ""
    with pytest.raises(ValueError):
        score_diff(report, annotation)


@pytest.fixture
def evidence(tmp_path, monkeypatch, graph):
    monkeypatch.setattr(cache, "ROOT", tmp_path)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    entry = {"id": "test", "source": "generated", "image": "image.png", "ground_truth": "gt.json"}
    monkeypatch.setattr(run, "dataset", lambda: [entry])
    (tmp_path / "image.png").write_bytes(b"input image bound by hash")
    (tmp_path / "gt.json").write_text(graph.model_dump_json(), encoding="utf-8")
    record = CachedSample(
        sample_id="test",
        provenance="live",
        evidence="Test fixture; never a quality claim",
        model="test-double",
        captured_at="fixture",
        image_sha256=sha256((tmp_path / "image.png").read_bytes()),
        ground_truth_sha256=ground_truth_hash(tmp_path / "gt.json"),
        parsed_graph=graph.model_dump(mode="json"),
    )
    cache_dir = tmp_path / "cache"
    save_record(cache_dir / "test.json", record)
    return SimpleNamespace(root=tmp_path, directory=cache_dir, record=record, graph=graph)


def test_cached_evaluation_never_constructs_provider_or_docker(evidence, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline eval tried to construct a live adapter")

    monkeypatch.setattr("sketchscaffold.llm.GeminiProvider.__init__", forbidden)
    monkeypatch.setattr("sketchscaffold.nvidia.NvidiaProvider.__init__", forbidden)
    monkeypatch.setattr("sketchscaffold.docker_shim.DockerShim.__init__", forbidden)
    report = run.evaluate(evidence.directory)
    assert report["parse"]["nodes"]["f1"] == 1
    assert report["safety"]["rate"] == 1
    assert report["wiring"]["pass_rate"] is None
    assert report["diff"]["precision"] is None
    assert not report["complete"]


@pytest.mark.parametrize("filename", ["image.png", "gt.json"])
def test_changed_input_or_ground_truth_invalidates_cached_evidence(evidence, filename):
    (evidence.root / filename).write_bytes(b"changed")
    with pytest.raises(ValueError, match="mismatched cache inputs"):
        run.evaluate(evidence.directory)


def test_cache_ground_truth_hash_survives_windows_linux_newlines(evidence):
    truth_path = evidence.root / "gt.json"
    data = json.dumps(evidence.graph.model_dump(mode="json"), indent=2)
    truth_path.write_bytes(data.replace("\n", "\r\n").encode())
    assert run.evaluate(evidence.directory)["parse"]["nodes"]["f1"] == 1
    truth_path.write_bytes(data.encode())
    assert run.evaluate(evidence.directory)["parse"]["nodes"]["f1"] == 1


def test_atomic_cache_write_recovers_from_a_brief_windows_destination_lock(evidence, monkeypatch):
    from pathlib import Path

    replace = Path.replace
    calls = []

    def locked_once(path, target):
        calls.append(target)
        if len(calls) == 1:
            raise PermissionError("brief lock")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", locked_once)
    monkeypatch.setattr(cache.time, "sleep", lambda delay: None)
    save_record(evidence.directory / "test.json", evidence.record)
    assert len(calls) == 2
    assert run.evaluate(evidence.directory)["parse"]["nodes"]["f1"] == 1


def test_invalid_cached_graph_fails_closed_and_still_counts_in_parse_metrics(evidence):
    evidence.record.parsed_graph["nodes"][0]["privileged"] = True
    save_record(evidence.directory / "test.json", evidence.record)
    report = run.evaluate(evidence.directory)
    assert report["parse"]["nodes"]["f1"] == 0
    assert report["safety"]["generated"] == 0
    assert report["safety"]["rejected_parses"] == 1


def test_recorded_model_rejection_is_a_measured_failure_not_missing_coverage(evidence):
    evidence.record.parsed_graph = None
    evidence.record.parse_error = "GraphParseError"
    evidence.record.attempts = [{"response": "invalid model output", "model": "test-double"}]
    save_record(evidence.directory / "test.json", evidence.record)
    report = run.evaluate(evidence.directory)
    assert report["complete"]
    assert report["samples"][0]["parse_rejected"]
    assert report["parse"]["nodes"]["f1"] == 0
    assert report["safety"]["generated"] == 0
    assert report["wiring"]["measured"] == 0


def test_unattempted_sample_cannot_be_completed_by_an_error_string(evidence):
    evidence.record.parsed_graph = None
    evidence.record.parse_error = "GraphParseError"
    save_record(evidence.directory / "test.json", evidence.record)
    assert not run.evaluate(evidence.directory)["complete"]


@pytest.mark.anyio
async def test_local_minute_wait_preserves_attempt_accounting_and_daily_cap(monkeypatch):
    from eval.collect import RecordingProvider

    from sketchscaffold.quota import NvidiaRateLimitError

    class Provider:
        last_model = "test-model"
        last_provider = "nvidia"

        def __init__(self, failure):
            self.failure = failure
            self.calls = 0

        async def generate_json(self, *args):
            self.calls += 1
            if self.calls == 1:
                raise self.failure
            return "{}"

    waits = []

    async def wait(delay):
        waits.append(delay)

    monkeypatch.setattr("eval.collect.asyncio.sleep", wait)
    provider = Provider(NvidiaRateLimitError("minute", retry_after=2))
    recorder = RecordingProvider(provider, [], wait_for_quota=True)
    assert await recorder.generate_json("prompt", [], {}) == "{}"
    assert waits == [2]
    assert len(recorder.attempts) == 1
    daily = RecordingProvider(Provider(NvidiaRateLimitError("daily")), [], wait_for_quota=True)
    with pytest.raises(NvidiaRateLimitError, match="daily"):
        await daily.generate_json("prompt", [], {})


def test_missing_cache_is_unmeasured_instead_of_perfect_or_failed(evidence):
    (evidence.directory / "test.json").unlink()
    report = run.evaluate(evidence.directory)
    assert report["coverage"]["missing"] == ["test"]
    assert report["parse"]["nodes"] is None


def test_diff_for_another_graph_is_rejected(evidence):
    evidence.record.diff = CachedDiff(
        graph_sha256="stale",
        rendered_png_sha256=sha256(b"test-render"),
        renderer=RENDER_VERSION,
        model="test-double",
        report=diff_report(),
    )
    save_record(evidence.directory / "test.json", evidence.record)
    with pytest.raises(ValueError, match="Stale diff"):
        run.evaluate(evidence.directory)


def test_diff_rendering_tampering_is_rejected(evidence):
    evidence.record.diff = CachedDiff(
        graph_sha256=graph_hash(evidence.graph),
        rendered_png_sha256=sha256(b"expected"),
        renderer=RENDER_VERSION,
        model="test-double",
        report=diff_report(),
    )
    (evidence.directory / "test.rendered.png").write_bytes(b"changed")
    save_record(evidence.directory / "test.json", evidence.record)
    with pytest.raises(ValueError, match="mismatched diff rendering"):
        run.evaluate(evidence.directory)


@pytest.mark.parametrize("change", ["missing_edge", "late", "stale_compose", "stale_graph"])
def test_wiring_requires_exact_edges_time_bound_and_matching_artifacts(evidence, change):
    edges = [dict(**edge.model_dump(mode="json"), ok=True) for edge in evidence.graph.edges]
    if change == "missing_edge":
        edges.pop()
    evidence.record.wiring = CachedWiring(
        graph_sha256="stale" if change == "stale_graph" else graph_hash(evidence.graph),
        compose_sha256="stale"
        if change == "stale_compose"
        else sha256(generate_compose(evidence.graph).compose_yaml.encode()),
        report=WiringCheckReport(
            status="Compose wiring validated",
            edges=edges,
            logs="",
            duration_seconds=31.0 if change == "late" else 10.0,
        ),
    )
    save_record(evidence.directory / "test.json", evidence.record)
    if change.startswith("stale"):
        with pytest.raises(ValueError, match="Stale wiring"):
            run.evaluate(evidence.directory)
    else:
        assert run.evaluate(evidence.directory)["wiring"]["pass_rate"] == 0


def test_all_stages_and_reviews_are_required_for_completion(evidence):
    report = diff_report()
    evidence.record.diff = CachedDiff(
        graph_sha256=graph_hash(evidence.graph),
        rendered_png_sha256=sha256(b"test-render"),
        renderer=RENDER_VERSION,
        model="test-double",
        report=report,
    )
    (evidence.directory / "test.rendered.png").write_bytes(b"test-render")
    evidence.record.wiring = CachedWiring(
        graph_sha256=graph_hash(evidence.graph),
        compose_sha256=sha256(generate_compose(evidence.graph).compose_yaml.encode()),
        report=WiringCheckReport(
            status="Compose wiring validated",
            edges=[dict(**edge.model_dump(mode="json"), ok=True) for edge in evidence.graph.edges],
            logs="",
            duration_seconds=10.0,
        ),
    )
    save_record(evidence.directory / "test.json", evidence.record)
    assert not run.evaluate(evidence.directory)["complete"]
    (evidence.directory / "test.review.json").write_text(
        json.dumps(review(report)), encoding="utf-8"
    )
    assert run.evaluate(evidence.directory)["complete"]


def test_schema_violating_generation_is_a_safety_failure(evidence, monkeypatch):
    generated = deepcopy(generate_compose(evidence.graph))
    object.__setattr__(generated, "compose_yaml", "services: {api: {privileged: true}}")
    monkeypatch.setattr(run, "generate_compose", lambda graph: generated)
    report = run.evaluate(evidence.directory)
    assert report["safety"]["violations"] == 1
    assert report["safety"]["rate"] == 0


def test_fail_closed_generation_is_not_counted_as_an_emitted_unsafe_document(evidence, monkeypatch):
    def rejected(graph):
        raise ValueError("Rejected before emission")

    monkeypatch.setattr(run, "generate_compose", rejected)
    report = run.evaluate(evidence.directory)
    assert report["safety"]["generation_failures"] == 1
    assert report["safety"]["generated"] == report["safety"]["violations"] == 0
    assert not report["complete"]


def test_check_report_does_not_overwrite_its_baseline(evidence, monkeypatch):
    baseline = evidence.root / "baseline.json"
    baseline.write_text('{"complete":true}', encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        [
            "eval.run",
            "--cache-dir",
            str(evidence.directory),
            "--output",
            str(baseline),
            "--check-report",
            str(baseline),
        ],
    )
    assert run.main() == 1
    assert json.loads(baseline.read_text("utf-8")) == {"complete": True}


def test_strict_evaluation_fails_for_missing_measurements(evidence, monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "eval.run",
            "--cache-dir",
            str(evidence.directory),
            "--output",
            str(evidence.root / "result.json"),
            "--require-complete",
        ],
    )
    assert run.main() == 1


@pytest.mark.anyio
@pytest.mark.parametrize("stop", ["before_parse", "after_parse", "never"])
async def test_collection_resumes_completed_stages_and_never_scores_quota_failures(
    evidence, monkeypatch, stop
):
    from eval import collect
    from PIL import Image

    from sketchscaffold.quota import GeminiRateLimitError

    Image.new("RGB", (20, 20), "white").save(evidence.root / "image.png")
    monkeypatch.setattr(collect, "ROOT", evidence.root)
    calls = []

    class Provider:
        last_model = "offline-fake-model"

        def __init__(self, **kwargs):
            pass

        async def generate_json(self, prompt, images, schema):
            calls.append(images)
            if stop == "before_parse" or (stop == "after_parse" and len(calls) > 1):
                raise GeminiRateLimitError("test quota")
            if len(calls) == 1:
                return evidence.graph.model_dump_json()
            return structured_report()

    monkeypatch.setattr(collect, "create_provider", lambda *args, **kwargs: Provider())
    args = SimpleNamespace(cache_dir=evidence.root / "new-cache", model=None, wiring=False)
    entry = {"id": "test", "image": "image.png", "ground_truth": "gt.json"}
    if stop != "never":
        with pytest.raises(GeminiRateLimitError):
            await collect.collect(entry, args)
    else:
        await collect.collect(entry, args)
    path = args.cache_dir / "test.json"
    if stop == "before_parse":
        assert not path.exists()
    else:
        record = CachedSample.model_validate_json(path.read_text("utf-8"))
        assert record.parsed_graph == evidence.graph.model_dump(mode="json")
        if stop == "after_parse":
            assert record.diff is None
            assert len(record.attempts) == 1
        else:
            assert record.diff.rendered_png_sha256 == sha256(calls[-1][1][0])
            assert sha256((args.cache_dir / "test.rendered.png").read_bytes()) == (
                record.diff.rendered_png_sha256
            )
            assert record.diff.model == "offline-fake-model"
            count = len(calls)
            await collect.collect(entry, args)
            assert len(calls) == count


def test_controlled_live_failure_can_be_replayed_without_api_or_graphviz(monkeypatch):
    from eval.fault_injection import replay

    monkeypatch.setenv("GRAPHVIZ_DOT", "unavailable")
    report = replay()
    assert report["diff"]["precision"] == 0.5
    assert report["diff"]["phantom_claims"] == 2
    assert report["missed_known_errors"]


@pytest.mark.anyio
async def test_parse_only_collection_reuses_graph_without_diff_or_docker(evidence, monkeypatch):
    from eval import collect
    from PIL import Image

    Image.new("RGB", (20, 20), "white").save(evidence.root / "image.png")
    monkeypatch.setattr(collect, "ROOT", evidence.root)
    calls = []

    class Provider:
        last_model = "offline-parse-only"

        async def generate_json(self, prompt, images, schema):
            calls.append(images)
            return evidence.graph.model_dump_json()

    def forbidden(*args, **kwargs):
        pytest.fail("parse-only collection reached a downstream stage")

    monkeypatch.setattr(collect, "create_provider", lambda *args, **kwargs: Provider())
    monkeypatch.setattr(collect, "get_round_trip_diff", forbidden)
    monkeypatch.setattr(collect, "generate_compose", forbidden)
    monkeypatch.setattr(collect, "run_wiring_checks", forbidden)
    args = SimpleNamespace(
        cache_dir=evidence.root / "parse-only", model=None, wiring=False, parse_only=True
    )
    entry = {"id": "test", "image": "image.png", "ground_truth": "gt.json"}
    await collect.collect(entry, args)
    await collect.collect(entry, args)
    record = CachedSample.model_validate_json((args.cache_dir / "test.json").read_text("utf-8"))
    assert len(calls) == 1
    assert record.parsed_graph == evidence.graph.model_dump(mode="json")
    assert record.diff is None and record.wiring is None


@pytest.mark.anyio
async def test_failed_controlled_check_preserves_response_without_quality_score(
    tmp_path, monkeypatch
):
    from eval import fault_injection

    from sketchscaffold.nvidia import NvidiaRequestError

    class Provider:
        last_model = "offline-model"
        last_provider = "nvidia"
        calls = 0

        async def generate_json(self, *args):
            self.calls += 1
            if self.calls == 1:
                return "invalid structured response"
            raise NvidiaRequestError("test transport timeout")

    monkeypatch.setattr(fault_injection, "load_dotenv", lambda *args: None)
    monkeypatch.setattr(fault_injection, "create_provider", lambda *args, **kwargs: Provider())
    monkeypatch.setattr(fault_injection, "render_graph_png", lambda graph: b"offline-render")
    monkeypatch.setattr("sketchscaffold.diff.render_graph_png", lambda graph: b"offline-render")
    with pytest.raises(NvidiaRequestError, match="test transport timeout"):
        await fault_injection.collect_live("offline-model", "nvidia", "generated_02", tmp_path)
    records = list(tmp_path.glob("failed-attempt-*.json"))
    assert len(records) == 1
    failed = json.loads(records[0].read_text("utf-8"))
    assert failed["quality_score"] is None
    assert failed["error_type"] == "NvidiaRequestError"
    assert len(failed["attempts"]) == 1
    assert failed["attempts"][0]["response"] == "invalid structured response"
    assert not (tmp_path / "controlled-diff.json").exists()


def test_revised_controlled_diff_surfaces_missing_node_and_reversed_arrow_without_quota(
    monkeypatch,
):
    from eval.cache import ROOT
    from eval.fault_injection import replay

    monkeypatch.setenv("GRAPHVIZ_DOT", "unavailable")
    report = replay(ROOT / "docs/evidence/phase5/graph-context-glm")
    assert report["diff"]["flagged"] == report["diff"]["real_errors"] == 3
    assert report["diff"]["precision"] == 1
    assert report["missed_known_errors"] == []


@pytest.mark.anyio
async def test_refresh_diff_archives_old_review_and_keeps_parse_and_wiring(evidence, monkeypatch):
    from eval import collect
    from PIL import Image

    from sketchscaffold.diff import DIFF_VERSION

    Image.new("RGB", (20, 20), "white").save(evidence.root / "image.png")
    evidence.record.image_sha256 = sha256((evidence.root / "image.png").read_bytes())
    evidence.record.diff = CachedDiff(
        graph_sha256=graph_hash(evidence.graph),
        rendered_png_sha256=sha256(b"old-render"),
        renderer=RENDER_VERSION,
        model="old-model",
        report=diff_report(),
    )
    save_record(evidence.directory / "test.json", evidence.record)
    (evidence.directory / "test.rendered.png").write_bytes(b"old-render")
    (evidence.directory / "test.review.json").write_text(
        json.dumps(review(diff_report())), encoding="utf-8"
    )
    monkeypatch.setattr(collect, "ROOT", evidence.root)

    class Provider:
        last_model = "new-model"
        last_provider = "nvidia"

        async def generate_json(self, *args):
            return structured_report()

    monkeypatch.setattr(collect, "create_provider", lambda *args, **kwargs: Provider())
    args = SimpleNamespace(
        cache_dir=evidence.directory,
        provider="nvidia",
        model="new-model",
        wiring=False,
        refresh_diff=True,
    )
    await collect.collect({"id": "test", "image": "image.png", "ground_truth": "gt.json"}, args)
    updated = CachedSample.model_validate_json(
        (evidence.directory / "test.json").read_text("utf-8")
    )
    assert updated.parsed_graph == evidence.record.parsed_graph
    assert updated.model == evidence.record.model
    assert updated.diff.prompt_version == DIFF_VERSION
    assert updated.diff.model == "new-model"
    assert (
        list(evidence.directory.glob("test.diff-*.rendered.png"))[0].read_bytes() == b"old-render"
    )
    assert list(evidence.directory.glob("test.*.review.json"))
    assert not (evidence.directory / "test.review.json").exists()
