"""NIM capabilities, quota accounting, and fallback behavior without network calls."""

from types import SimpleNamespace

import httpx
import pytest

from sketchscaffold import llm
from sketchscaffold.nvidia import (
    GLM_MODEL,
    MINIMAX_MODEL,
    NEMOTRON_MODEL,
    NVIDIA_URL,
    OMNI_MODEL,
    NvidiaConfigurationError,
    NvidiaProvider,
    NvidiaRequestError,
)
from sketchscaffold.quota import GeminiRateLimitError, NvidiaRateLimitError


class Quota:
    def __init__(self, failure=None):
        self.calls = 0
        self.failure = failure

    def reserve(self):
        if self.failure:
            raise self.failure
        self.calls += 1


def reply(content="{}", finish="stop"):
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {"content": content, "reasoning": "never use this as the answer"},
                    "finish_reason": finish,
                }
            ]
        },
    )


def adapter(results, model=MINIMAX_MODEL, fallback=GLM_MODEL, quota=None):
    requests = []

    def send(request):
        requests.append(request)
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    client = httpx.Client(transport=httpx.MockTransport(send))
    provider = NvidiaProvider(
        api_key="offline-test-key",
        model=model,
        fallback_model=fallback,
        client=client,
        quota=quota or Quota(),
    )
    return provider, requests, client


@pytest.mark.parametrize("model", [MINIMAX_MODEL, GLM_MODEL, OMNI_MODEL])
def test_image_requests_keep_original_bytes_and_use_correct_model_parameters(model):
    import json

    provider, requests, client = adapter([reply()], model=model)
    with client:
        assert provider._generate_json_sync("read sketch", [(b"png", "image/png")], {}) == "{}"
    request = requests[0]
    body = json.loads(request.content)
    assert str(request.url) == NVIDIA_URL
    assert request.headers["authorization"] == "Bearer offline-test-key"
    assert body["messages"][1]["content"][1]["image_url"]["url"] == "data:image/png;base64,cG5n"
    assert not body["stream"]
    if model == OMNI_MODEL:
        assert "response_format" not in body
        assert body["chat_template_kwargs"] == {"enable_thinking": False}
    else:
        assert body["response_format"]["json_schema"]["strict"] is True
    assert provider.last_model == model
    assert provider.last_provider == "nvidia"


def test_text_only_model_is_rejected_before_budget_or_transmission():
    quota = Quota()
    provider, requests, client = adapter([reply()], model=NEMOTRON_MODEL, quota=quota)
    with client, pytest.raises(NvidiaConfigurationError, match="text-only"):
        provider._generate_json_sync("read sketch", [(b"png", "image/png")], {})
    assert quota.calls == 0
    assert not requests


def test_omni_rejects_unsupported_webp_before_transmission():
    quota = Quota()
    provider, requests, client = adapter([reply()], model=OMNI_MODEL, quota=quota)
    with client, pytest.raises(NvidiaConfigurationError, match="image format"):
        provider._generate_json_sync("prompt", [(b"webp", "image/webp")], {})
    assert quota.calls == 0
    assert not requests


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_transient_errors_fall_back_once_and_charge_each_attempt(status):
    import json

    quota = Quota()
    provider, requests, client = adapter([httpx.Response(status), reply()], quota=quota)
    with client:
        assert provider._generate_json_sync("read sketch", [(b"png", "image/png")], {}) == "{}"
    assert [json.loads(r.content)["model"] for r in requests] == [MINIMAX_MODEL, GLM_MODEL]
    assert quota.calls == 2
    assert provider.last_model == GLM_MODEL


@pytest.mark.parametrize("status", [202, 400, 401, 403, 404, 422, 429])
def test_bad_requests_auth_and_provider_rate_limits_do_not_trigger_fallback(status):
    provider, requests, client = adapter([httpx.Response(status, text="sensitive-provider-body")])
    with client, pytest.raises(NvidiaRequestError) as error:
        provider._generate_json_sync("prompt", [], {})
    assert len(requests) == 1
    assert error.value.status_code == status
    assert "sensitive-provider-body" not in str(error.value)
    assert "offline-test-key" not in str(error.value)


def test_exhausted_local_budget_blocks_transmission_and_fallback():
    provider, requests, client = adapter([reply()], quota=Quota(NvidiaRateLimitError("budget")))
    with client, pytest.raises(NvidiaRateLimitError):
        provider._generate_json_sync("prompt", [], {})
    assert not requests


@pytest.mark.parametrize(
    "response",
    [
        reply("", "stop"),
        reply("{}", "length"),
        reply("x" * 64001),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, text="invalid JSON"),
    ],
)
def test_invalid_or_truncated_envelopes_fail_without_model_shopping(response):
    provider, requests, client = adapter([response])
    with client, pytest.raises(NvidiaRequestError, match="incomplete or invalid"):
        provider._generate_json_sync("prompt", [], {})
    assert len(requests) == 1


def test_text_only_fallback_never_receives_images():
    provider, requests, client = adapter([httpx.Response(503)], fallback=NEMOTRON_MODEL)
    with client, pytest.raises(NvidiaRequestError):
        provider._generate_json_sync("prompt", [(b"png", "image/png")], {})
    assert len(requests) == 1


def test_missing_key_and_unknown_models_fail_before_transmission(monkeypatch):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    with pytest.raises(NvidiaConfigurationError, match="NVIDIA_API_KEY"):
        NvidiaProvider()
    with pytest.raises(NvidiaConfigurationError, match="supported"):
        NvidiaProvider(api_key="test", model="unknown")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        GeminiRateLimitError("local budget"),
        llm.GeminiConfigurationError("missing key"),
        llm.GeminiRequestError("unavailable", 503),
    ],
)
async def test_auto_uses_independent_nvidia_budget_for_local_cap_or_availability(
    monkeypatch, failure
):
    from sketchscaffold import nvidia

    class Gemini:
        def __init__(self, **kwargs):
            raise failure

    calls = []

    class Nvidia:
        last_model = OMNI_MODEL

        async def generate_json(self, *args):
            calls.append(args)
            return "{}"

    monkeypatch.setenv("NVIDIA_API_KEY", "test")
    monkeypatch.setattr(llm, "GeminiProvider", Gemini)
    monkeypatch.setattr(nvidia, "NvidiaProvider", Nvidia)
    provider = llm.create_provider("auto")
    assert await provider.generate_json("prompt", [(b"png", "image/png")], {}) == "{}"
    assert len(calls) == 1
    assert provider.last_provider == "nvidia" and provider.last_model == OMNI_MODEL


@pytest.mark.anyio
@pytest.mark.parametrize("status", [400, 401, 403, 429])
async def test_auto_stops_on_gemini_auth_bad_requests_and_upstream_rate_limits(monkeypatch, status):
    class Gemini:
        def __init__(self, **kwargs):
            raise llm.GeminiRequestError("request failed", status)

    monkeypatch.setenv("NVIDIA_API_KEY", "test")
    monkeypatch.setattr(llm, "GeminiProvider", Gemini)
    with pytest.raises(llm.GeminiRequestError):
        await llm.create_provider("auto").generate_json("prompt", [], {})


def test_factory_keeps_explicit_provider_selection_and_rejects_typos(monkeypatch):
    dummy = SimpleNamespace(last_model="fake")
    monkeypatch.setattr(llm, "GeminiProvider", lambda **kwargs: dummy)
    assert llm.create_provider("gemini", "gemini-test") is dummy
    with pytest.raises(ValueError, match="VLM_PROVIDER"):
        llm.create_provider("nvida")


def test_diff_model_can_be_selected_independently_and_comparisons_disable_fallback(monkeypatch):
    from sketchscaffold import nvidia

    calls = []

    def provider(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(**kwargs)

    monkeypatch.setattr(nvidia, "NvidiaProvider", provider)
    monkeypatch.delenv("VLM_DIFF_MODEL", raising=False)
    monkeypatch.delenv("NVIDIA_DIFF_MODEL", raising=False)
    monkeypatch.delenv("NVIDIA_MODEL", raising=False)
    assert llm.create_provider("nvidia", task="diff").model == MINIMAX_MODEL
    monkeypatch.setenv("VLM_DIFF_PROVIDER", "nvidia")
    monkeypatch.setenv("VLM_DIFF_MODEL", OMNI_MODEL)
    assert llm.create_provider(task="diff").model == OMNI_MODEL
    llm.create_provider("nvidia", MINIMAX_MODEL, allow_fallback=False)
    assert calls[-1]["fallback_model"] == ""
