"""Tests for the Gemini adapter without contacting the provider."""

from types import SimpleNamespace

import pytest

from sketchscaffold.llm import GeminiConfigurationError, GeminiProvider, GeminiRequestError
from sketchscaffold.quota import GeminiQuota, GeminiRateLimitError


class FakeInteractions:
    def __init__(self, output_text: str | None = "{}", failure: Exception | None = None) -> None:
        self.output_text = output_text
        self.failure = failure
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        if self.failure:
            raise self.failure
        return SimpleNamespace(output_text=self.output_text)


def test_gemini_request_uses_inline_images_structured_json_and_no_storage() -> None:
    interactions = FakeInteractions()
    provider = GeminiProvider(
        api_key="server-test-key", client=SimpleNamespace(interactions=interactions)
    )

    output = provider._generate_json_sync(
        "read this", [(b"png-data", "image/png")], {"type": "object"}
    )

    assert output == "{}"
    request = interactions.requests[0]
    assert request["model"] == "gemini-3.8-flash"
    assert request["store"] is False
    assert request["response_format"]["mime_type"] == "application/json"
    assert request["input"][1] == {
        "type": "image",
        "data": "cG5nLWRhdGE=",
        "mime_type": "image/png",
    }


def test_missing_server_key_fails_before_client_creation(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(GeminiConfigurationError, match="GEMINI_API_KEY"):
        GeminiProvider()


def test_provider_errors_are_sanitized() -> None:
    secret = "sensitive-test-key"
    interactions = FakeInteractions(failure=RuntimeError(secret))
    provider = GeminiProvider(api_key=secret, client=SimpleNamespace(interactions=interactions))

    with pytest.raises(GeminiRequestError, match="request failed") as error:
        provider._generate_json_sync("prompt", [], {"type": "object"})

    assert secret not in str(error.value)


def test_provider_rejects_empty_and_oversized_outputs() -> None:
    empty_provider = GeminiProvider(client=SimpleNamespace(interactions=FakeInteractions(" ")))
    large_provider = GeminiProvider(
        client=SimpleNamespace(interactions=FakeInteractions("x" * 64_001))
    )

    with pytest.raises(GeminiRequestError, match="empty or oversized"):
        empty_provider._generate_json_sync("prompt", [], {"type": "object"})
    with pytest.raises(GeminiRequestError, match="empty or oversized"):
        large_provider._generate_json_sync("prompt", [], {"type": "object"})


def test_http_hook_blocks_sixth_attempt_before_transmission(tmp_path, monkeypatch) -> None:
    import httpx
    from google.genai import types

    from sketchscaffold import llm

    transmitted = []
    real_client = httpx.Client
    clients = []
    # Resolve the SDK's client annotation before replacing the HTTP constructor.
    types.HttpOptions()

    class OfflineClient(real_client):
        def __init__(self, **kwargs):
            def respond(request):
                transmitted.append(request)
                return httpx.Response(200, json={})

            super().__init__(transport=httpx.MockTransport(respond), **kwargs)
            clients.append(self)

    monkeypatch.setattr(httpx, "Client", OfflineClient)
    monkeypatch.setattr(llm, "GeminiQuota", lambda: GeminiQuota(tmp_path / "quota.sqlite3"))
    provider = GeminiProvider(api_key="offline-test-key")
    try:
        for _ in range(5):
            clients[0].get("https://offline.invalid/test")
        with pytest.raises(GeminiRateLimitError, match="minute"):
            clients[0].get("https://offline.invalid/test")
        assert len(transmitted) == 5
    finally:
        provider.close()
    assert clients[0].is_closed


def test_provider_explicitly_closes_its_custom_transport_without_network_calls():
    provider = GeminiProvider(api_key="offline-test-key")
    transport = provider._transport
    try:
        assert not transport.is_closed
    finally:
        provider.close()
    assert transport.is_closed
    provider.close()  # Cleanup is safe to repeat.


def test_provider_does_not_close_an_injected_sdk_client():
    closed = []
    client = SimpleNamespace(close=lambda: closed.append(True))
    GeminiProvider(client=client).close()
    assert not closed


def test_sdk_initialization_failure_closes_the_owned_transport(monkeypatch):
    import httpx
    from google import genai
    from google.genai import types

    real_client = httpx.Client
    clients = []
    initialization_attempts = []
    types.HttpOptions()

    def transport(**kwargs):
        instance = real_client(**kwargs)
        clients.append(instance)
        return instance

    def fail(**kwargs):
        initialization_attempts.append(True)
        raise RuntimeError("must not appear in the public error")

    monkeypatch.setattr(httpx, "Client", transport)
    monkeypatch.setattr(genai, "Client", fail)
    with pytest.raises(GeminiConfigurationError, match="initialization failed"):
        GeminiProvider(api_key="offline-test-key")
    assert len(clients) == 1
    assert clients[0].is_closed
    assert initialization_attempts == [True]


class StatusError(RuntimeError):
    def __init__(self, status):
        self.status_code = status


class SequencedInteractions:
    def __init__(self, results):
        self.results = iter(results)
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return SimpleNamespace(output_text=result)


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_transient_failure_uses_lite_with_same_image_and_schema(status):
    interactions = SequencedInteractions([StatusError(status), "{}"])
    provider = GeminiProvider(client=SimpleNamespace(interactions=interactions))
    assert provider._generate_json_sync("parse", [(b"image", "image/png")], {}) == "{}"
    first, second = interactions.requests
    assert first["model"] == "gemini-3.8-flash"
    assert second == {**first, "model": "gemini-3.5-flash-lite"}
    assert provider.last_model == "gemini-3.5-flash-lite"


@pytest.mark.parametrize(
    "error",
    [
        StatusError(400),
        StatusError(403),
        StatusError(429),
        GeminiRateLimitError("budget exhausted"),
    ],
)
def test_fallback_does_not_bypass_configuration_or_quota_errors(error):
    interactions = SequencedInteractions([error, "{}"])
    provider = GeminiProvider(client=SimpleNamespace(interactions=interactions))
    with pytest.raises((GeminiRequestError, GeminiRateLimitError)):
        provider._generate_json_sync("parse", [], {})
    assert len(interactions.requests) == 1


def test_fallback_failure_stops_and_sanitizes_error():
    interactions = SequencedInteractions([StatusError(503), StatusError(503)])
    provider = GeminiProvider(client=SimpleNamespace(interactions=interactions))
    with pytest.raises(GeminiRequestError, match="HTTP 503"):
        provider._generate_json_sync("parse", [], {})
    assert len(interactions.requests) == 2


def test_duplicate_or_disabled_fallback_is_not_called():
    for fallback in ["", "gemini-3.8-flash"]:
        interactions = SequencedInteractions([StatusError(503), "{}"])
        provider = GeminiProvider(
            client=SimpleNamespace(interactions=interactions), fallback_model=fallback
        )
        with pytest.raises(GeminiRequestError):
            provider._generate_json_sync("parse", [], {})
        assert len(interactions.requests) == 1
