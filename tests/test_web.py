"""The public demo routes models explicitly and never executes generated stacks."""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from sketchscaffold.demo_budget import CombinedQuota, DemoBudget
from sketchscaffold.quota import RequestBudgetError
from sketchscaffold.web import CHOICES, create_app

GRAPH = {"nodes": [{"id": "api", "label": "API", "kind": "fastapi"}], "edges": []}
REPORT = {
    "schema_version": "structured-v1",
    "missed_nodes": [],
    "extra_nodes": [],
    "misread_arrows": [],
    "uncertain_observations": [],
    "summary": "No clear mismatch.",
}


@pytest.fixture
def web(tmp_path):
    calls = []

    class Provider:
        def __init__(self, choice):
            self.choice = choice
            self.last_model = CHOICES[choice]["model"]
            self.last_provider = CHOICES[choice]["provider"]

        async def generate_json(self, prompt, images, schema):
            calls.append((self.choice, len(images)))
            return json.dumps(REPORT if len(images) == 2 else GRAPH)

    budget = DemoBudget(tmp_path / "demo.db")
    app = create_app(budget=budget, provider_factory=Provider, live_enabled=True)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, calls, budget


def image_request(model="minimax"):
    data = BytesIO()
    Image.new("RGB", (25, 25), "white").save(data, format="PNG")
    return {
        "model": model,
        "mime_type": "image/png",
        "image_base64": base64.b64encode(data.getvalue()).decode(),
    }


@pytest.mark.parametrize("choice", ["gemini", "minimax"])
def test_live_parse_and_diff_use_explicit_model_and_return_actual_attribution(web, choice):
    client, calls, _ = web
    parsed = client.post("/api/parse", json=image_request(choice))
    assert parsed.status_code == 200
    result = parsed.json()
    assert result["model"] == CHOICES[choice]["model"]
    assert result["provider"] == CHOICES[choice]["provider"]
    assert "services:" in result["compose_yaml"]
    assert base64.b64decode(result["rendered_base64"]).startswith(b"\x89PNG")
    diff = client.post("/api/diff", json={**image_request(choice), "graph": result["graph"]})
    assert diff.status_code == 200
    assert diff.json()["model"] == CHOICES[choice]["model"]
    assert calls == [(choice, 1), (choice, 2)]


def test_examples_work_with_live_disabled_without_providers_or_graphviz(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setenv("GRAPHVIZ_DOT", "/missing-dot")

    def forbidden(choice):
        raise AssertionError("Saved examples must not call a provider")

    client = TestClient(
        create_app(
            budget=DemoBudget(tmp_path / "db"), provider_factory=forbidden, live_enabled=False
        )
    )
    options = client.get("/api/options").json()
    assert not options["live_enabled"]
    assert len(options["examples"]) == 4
    for listing in options["examples"]:
        sample = listing["id"]
        response = client.get("/api/examples/" + sample)
        assert response.status_code == 200
        record = response.json()
        assert record["provenance"] == "cached"
        assert record["model"]
        assert client.get(record["rendered_url"]).status_code == 200
        assert client.get(f"/examples/{sample}/original.png").status_code == 200
    assert client.post("/api/parse", json=image_request()).status_code == 503


def test_invalid_models_images_and_graph_fields_never_reach_a_provider(web):
    client, calls, _ = web
    for payload in (
        image_request("lightning"),
        {**image_request(), "image_base64": "secret-invalid"},
    ):
        response = client.post("/api/parse", json=payload)
        assert response.status_code == 422
        assert "secret-invalid" not in response.text
    response = client.post("/api/regenerate", json={"graph": {**GRAPH, "privileged": True}})
    assert response.status_code == 422
    assert not calls


def test_regeneration_returns_422_for_an_id_that_exceeds_the_compose_limit(web):
    client, calls, _ = web
    graph = {"nodes": [{"id": "a" * 64, "label": "Too long", "kind": "fastapi"}], "edges": []}
    response = client.post("/api/regenerate", json={"graph": graph})
    assert response.status_code == 422
    assert not calls


@pytest.mark.parametrize("fails", [False, True])
def test_web_closes_the_provider_on_success_and_provider_failure(tmp_path, monkeypatch, fails):
    closed = []

    class Provider:
        last_provider = "gemini"
        last_model = "offline-model"

        async def generate_json(self, *args):
            if fails:
                raise RuntimeError("private provider detail")
            return json.dumps(GRAPH)

        def close(self):
            closed.append(True)

    monkeypatch.setattr("sketchscaffold.web.render_graph_png", lambda graph: b"offline-render")
    app = create_app(
        budget=DemoBudget(tmp_path / "db"),
        provider_factory=lambda choice: Provider(),
        live_enabled=True,
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/parse", json=image_request("gemini"))
    assert response.status_code == (503 if fails else 200)
    assert "private provider detail" not in response.text
    assert closed == [True]


def test_manual_edits_regenerate_without_provider_calls_and_clear_diff(web):
    client, calls, _ = web
    response = client.post("/api/regenerate", json={"graph": GRAPH})
    assert response.status_code == 200
    assert response.json()["provenance"] == "edited"
    assert response.json()["diff"] is None
    assert not calls
    assert client.get("/api/run_wiring_checks").status_code == 404
    assert client.post("/api/execute", json={}).status_code == 404


def test_per_client_limit_does_not_block_saved_examples(web):
    client, calls, _ = web
    for _ in range(2):
        assert client.post("/api/parse", json=image_request()).status_code == 200
    response = client.post("/api/parse", json=image_request())
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    assert len(calls) == 2
    assert client.get("/api/examples/generated_01").status_code == 200


def test_streaming_body_size_is_bounded_even_without_content_length(web, monkeypatch):
    import sketchscaffold.web as module

    client, calls, _ = web
    monkeypatch.setattr(module, "MAX_BODY", 100)
    response = client.post("/api/parse", content=(b"x" * 60 for _ in range(3)))
    assert response.status_code == 413
    assert not calls


def test_trace_metrics_and_validation_omit_uploads_and_labels(web, caplog):
    client, _, _ = web
    caplog.set_level("INFO", logger="sketchscaffold.demo")
    response = client.post("/api/regenerate", json={"graph": GRAPH})
    assert response.status_code == 200
    metrics = client.get("/metrics").text
    assert 'operation="/api/regenerate",status="200"' in metrics
    assert "image_base64" not in caplog.text
    assert '"label"' not in caplog.text
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_shared_attempt_cap_is_atomic_and_survives_local_restarts(tmp_path):
    path = tmp_path / "budget.db"

    def reserve(_):
        try:
            DemoBudget(path, daily=3).reserve(now=1000)
        except RequestBudgetError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert sum(pool.map(reserve, range(10))) == 3
    with pytest.raises(RequestBudgetError, match="allowance"):
        DemoBudget(path, daily=3).reserve(now=1100)
    DemoBudget(path, daily=3).reserve(now=1000 + 86401)


def test_transport_budget_counts_failed_attempts_before_provider_reservation(tmp_path):
    class ProviderQuota:
        def reserve(self):
            raise RuntimeError("provider refuses transmission")

    budget = DemoBudget(tmp_path / "db", daily=1)
    with pytest.raises(RuntimeError):
        CombinedQuota(budget, ProviderQuota()).reserve()
    with pytest.raises(RequestBudgetError):
        budget.reserve()


def test_hosted_demo_requires_durable_quota_storage(monkeypatch):
    from sketchscaffold.demo_budget import configured_budget

    monkeypatch.setenv("K_SERVICE", "hosted-demo")
    monkeypatch.delenv("DEMO_QUOTA_PROJECT", raising=False)
    with pytest.raises(RuntimeError, match="durable"):
        configured_budget()


def test_cloud_client_limit_uses_platform_hop_not_spoofable_leftmost_ip(web, monkeypatch):
    client, _, _ = web
    monkeypatch.setenv("K_SERVICE", "sketchscaffold")
    for leftmost in ("192.0.2.1", "192.0.2.2"):
        response = client.post(
            "/api/parse",
            json=image_request(),
            headers={"X-Forwarded-For": leftmost + ", 203.0.113.9"},
        )
        assert response.status_code == 200
    assert (
        client.post(
            "/api/parse",
            json=image_request(),
            headers={"X-Forwarded-For": "192.0.2.3, 203.0.113.9"},
        ).status_code
        == 429
    )
    assert (
        client.post(
            "/api/parse", json=image_request(), headers={"X-Forwarded-For": "203.0.113.10"}
        ).status_code
        == 200
    )


@pytest.mark.anyio
async def test_gemini_demo_budget_error_is_not_wrapped_as_provider_failure():
    from types import SimpleNamespace

    from sketchscaffold.llm import GeminiProvider

    def reject(**kwargs):
        raise RequestBudgetError("Today's demo allowance is used")

    provider = GeminiProvider(
        client=SimpleNamespace(interactions=SimpleNamespace(create=reject)), fallback_model=""
    )
    with pytest.raises(RequestBudgetError):
        await provider.generate_json("prompt", [], {})
