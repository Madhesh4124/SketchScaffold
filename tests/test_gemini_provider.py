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

    from sketchscaffold import llm

    transmitted = []
    real_client = httpx.Client
    clients = []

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
        provider._client.close()
