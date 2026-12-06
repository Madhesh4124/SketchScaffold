"""Server-side Gemini adapter for schema-guided multimodal calls."""

from __future__ import annotations

import asyncio
import base64
import logging
import os
from collections.abc import Sequence
from typing import Protocol

from sketchscaffold.quota import GeminiQuota, GeminiRateLimitError, RequestBudgetError

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"
logger = logging.getLogger(__name__)


class GeminiConfigurationError(RuntimeError):
    """Raised when the server-side Gemini configuration is missing."""


class GeminiRequestError(RuntimeError):
    """A sanitized provider error that does not expose credentials or payloads."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class JsonProvider(Protocol):
    """The same structured-output contract for live and offline providers."""

    last_model: str
    last_provider: str

    async def generate_json(
        self, prompt: str, images: Sequence[tuple[bytes, str]], response_schema: dict
    ) -> str: ...


class GeminiProvider:
    """Small injectable adapter over Google's GenAI Interactions API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client=None,
        fallback_model: str | None = None,
        quota=None,
    ) -> None:
        live_client = client is None
        self._owns_client = live_client
        self._transport = None
        self._closed = False
        self._quota = quota if quota is not None else (GeminiQuota() if live_client else None)
        resolved_key = api_key or os.environ.get("GEMINI_API_KEY")
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.fallback_model = (
            os.environ.get("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)
            if fallback_model is None
            else fallback_model
        )
        if client is None and not resolved_key:
            raise GeminiConfigurationError("Set GEMINI_API_KEY in the MCP server environment")
        if client is None:
            try:
                import httpx
                from google import genai
                from google.genai import types

                transport = httpx.Client(
                    event_hooks={"request": [lambda request: self._quota.reserve()]},
                    timeout=60,
                )
                self._transport = transport

                client = genai.Client(
                    api_key=resolved_key,
                    http_options=types.HttpOptions(
                        httpx_client=transport,
                        retry_options=types.HttpRetryOptions(attempts=1),
                        timeout=60000,
                    ),
                )
            except Exception:
                if self._transport is not None:
                    self._transport.close()
                raise GeminiConfigurationError("Gemini client initialization failed") from None
        self._client = client
        self.last_model = self.model
        self.last_provider = "gemini"

    def close(self) -> None:
        """Release our SDK and custom transport without closing an injected client."""
        if not self._owns_client or self._closed:
            return
        self._closed = True
        try:
            self._client.close()
        finally:
            # GenAI leaves caller-supplied httpx clients to their caller to close.
            if self._transport is not None:
                self._transport.close()

    async def generate_json(
        self,
        prompt: str,
        images: Sequence[tuple[bytes, str]],
        response_schema: dict,
    ) -> str:
        """Send inline image data and return the provider's JSON text response."""
        return await asyncio.to_thread(self._generate_json_sync, prompt, images, response_schema)

    def _generate_json_sync(
        self,
        prompt: str,
        images: Sequence[tuple[bytes, str]],
        response_schema: dict,
    ) -> str:
        inputs: list[dict[str, str]] = [{"type": "text", "text": prompt}]
        inputs.extend(
            {
                "type": "image",
                "data": base64.b64encode(image_bytes).decode("ascii"),
                "mime_type": mime_type,
            }
            for image_bytes, mime_type in images
        )
        models = [self.model]
        if self.fallback_model and self.fallback_model != self.model:
            models.append(self.fallback_model)
        for index, model in enumerate(models):
            try:
                interaction = self._client.interactions.create(
                    model=model,
                    input=inputs,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": response_schema,
                    },
                    generation_config={"max_output_tokens": 4096},
                    store=False,
                )
                self.last_model = model
                break
            except RequestBudgetError:
                raise
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                if index == 0 and len(models) > 1 and status in {500, 502, 503, 504}:
                    logger.warning(
                        "Gemini primary unavailable (HTTP %s); using %s",
                        status,
                        self.fallback_model,
                    )
                    continue
                suffix = f" (HTTP {status})" if isinstance(status, int) else ""
                raise GeminiRequestError(
                    "Gemini request failed"
                    + suffix
                    + "; check model access and server configuration",
                    status_code=status if isinstance(status, int) else None,
                ) from None

        output = getattr(interaction, "output_text", None)
        if not isinstance(output, str) or not output.strip() or len(output) > 64_000:
            raise GeminiRequestError("Gemini returned an empty or oversized structured response")
        return output


def create_provider(
    provider: str | None = None,
    model: str | None = None,
    *,
    task: str = "parse",
    allow_fallback: bool = True,
) -> JsonProvider:
    """Choose explicitly, or lazily route Gemini availability failures to NVIDIA."""
    if task not in {"parse", "diff"}:
        raise ValueError("Provider task must be parse or diff")
    selected = (
        provider
        or os.environ.get(f"VLM_{task.upper()}_PROVIDER")
        or os.environ.get("VLM_PROVIDER", "auto")
    )
    model = model or os.environ.get(f"VLM_{task.upper()}_MODEL")
    options = {} if allow_fallback else {"fallback_model": ""}
    if selected == "gemini":
        return GeminiProvider(model=model, **options)
    if selected == "nvidia":
        from sketchscaffold.nvidia import NvidiaProvider

        if model is None and task == "diff":
            from sketchscaffold.nvidia import MINIMAX_MODEL

            model = os.environ.get("NVIDIA_DIFF_MODEL") or os.environ.get(
                "NVIDIA_MODEL", MINIMAX_MODEL
            )
        return NvidiaProvider(model=model, **options)
    if selected == "auto":
        return FallbackProvider(model=model, task=task, allow_fallback=allow_fallback)
    raise ValueError("VLM_PROVIDER must be auto, gemini or nvidia")


class FallbackProvider:
    """Fallback across independently budgeted providers, without a correction loop."""

    def __init__(self, model: str | None = None, task="parse", allow_fallback=True) -> None:
        self.model = model
        self.last_model = model or DEFAULT_GEMINI_MODEL
        self.last_provider = "gemini"
        self.task = task
        self.allow_fallback = allow_fallback

    async def generate_json(self, prompt, images, response_schema) -> str:
        try:
            options = {} if self.allow_fallback else {"fallback_model": ""}
            provider = GeminiProvider(model=self.model, **options)
            output = await provider.generate_json(prompt, images, response_schema)
        except (GeminiConfigurationError, GeminiRateLimitError):
            if not self.allow_fallback or not os.environ.get("NVIDIA_API_KEY"):
                raise
            return await self._nvidia(prompt, images, response_schema)
        except GeminiRequestError as exc:
            if (
                not self.allow_fallback
                or exc.status_code not in {500, 502, 503, 504}
                or not os.environ.get("NVIDIA_API_KEY")
            ):
                raise
            return await self._nvidia(prompt, images, response_schema)
        self.last_model = provider.last_model
        self.last_provider = "gemini"
        return output

    async def _nvidia(self, prompt, images, response_schema) -> str:
        from sketchscaffold.nvidia import MINIMAX_MODEL, NvidiaProvider

        provider = (
            NvidiaProvider(
                model=os.environ.get("NVIDIA_DIFF_MODEL")
                or os.environ.get("NVIDIA_MODEL", MINIMAX_MODEL)
            )
            if self.task == "diff"
            else NvidiaProvider()
        )
        output = await provider.generate_json(prompt, images, response_schema)
        self.last_model = provider.last_model
        self.last_provider = "nvidia"
        return output
