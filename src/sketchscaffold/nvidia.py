"""NVIDIA-hosted NIM adapter with capability checks and bounded fallback."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from collections.abc import Sequence

import httpx

from sketchscaffold.quota import NvidiaQuota

NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MINIMAX_MODEL = "minimaxai/minimax-m3.1-flash"
GLM_MODEL = "z-ai/glm-5.3-flash"
NEMOTRON_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
OMNI_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
VISION_MODELS = (MINIMAX_MODEL, GLM_MODEL, OMNI_MODEL)
SUPPORTED_MODELS = (*VISION_MODELS, NEMOTRON_MODEL)
IMAGE_MIMES = {
    MINIMAX_MODEL: {"image/png", "image/jpeg", "image/webp"},
    GLM_MODEL: {"image/png", "image/jpeg", "image/webp"},
    OMNI_MODEL: {"image/png", "image/jpeg"},
}


class NvidiaConfigurationError(RuntimeError):
    """Missing key or a model that cannot handle the requested input."""


class NvidiaRequestError(RuntimeError):
    """Sanitized error: never include credentials, provider bodies or images."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NvidiaProvider:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        fallback_model: str | None = None,
        client=None,
        quota=None,
    ) -> None:
        self.model = model or os.environ.get("NVIDIA_MODEL", MINIMAX_MODEL)
        self.fallback_model = (
            os.environ.get("NVIDIA_FALLBACK_MODEL", GLM_MODEL)
            if fallback_model is None
            else fallback_model
        )
        if self.model not in SUPPORTED_MODELS or (
            self.fallback_model and self.fallback_model not in SUPPORTED_MODELS
        ):
            raise NvidiaConfigurationError("Choose a supported NVIDIA model ID")
        self._api_key = api_key or os.environ.get("NVIDIA_API_KEY")
        if not self._api_key:
            raise NvidiaConfigurationError("Set NVIDIA_API_KEY in the server environment")
        self._client = client
        self._quota = quota if quota is not None else NvidiaQuota()
        self.last_model = self.model
        self.last_provider = "nvidia"

    async def generate_json(
        self, prompt: str, images: Sequence[tuple[bytes, str]], response_schema: dict
    ) -> str:
        return await asyncio.to_thread(self._generate_json_sync, prompt, images, response_schema)

    def _generate_json_sync(self, prompt, images, response_schema) -> str:
        if images and self.model not in VISION_MODELS:
            raise NvidiaConfigurationError(
                "Nemotron Lightning is text-only; choose MiniMax, GLM or Nano Omni"
            )
        if any(mime not in IMAGE_MIMES.get(self.model, set()) for _, mime in images):
            raise NvidiaConfigurationError(
                "Selected NVIDIA model does not support this image format"
            )
        content = [{"type": "text", "text": prompt}]
        for data, mime in images:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
                    },
                }
            )
        models = [self.model]
        if (
            self.fallback_model
            and self.fallback_model != self.model
            and all(mime in IMAGE_MIMES.get(self.fallback_model, set()) for _, mime in images)
        ):
            models.append(self.fallback_model)
        for index, model in enumerate(models):
            request = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "Return only a JSON object matching this schema: "
                        + json.dumps(response_schema),
                    },
                    {"role": "user", "content": content},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "sketchscaffold",
                        "schema": response_schema,
                        "strict": True,
                    },
                },
                "max_tokens": 8192,
                "temperature": 1.0,
                "top_p": 0.95,
                "stream": False,
            }
            if model == MINIMAX_MODEL:
                request["reasoning_effort"] = "low"
            if model == OMNI_MODEL:
                # Hosted Omni has no schema-constrained output. Ask for JSON and validate locally.
                request.pop("response_format")
                request["chat_template_kwargs"] = {"enable_thinking": False}
                request["temperature"] = 0.2
            # Every HTTP attempt, even a failed/fallback one, consumes this provider's budget.
            self._quota.reserve()
            try:
                if self._client is not None:
                    response = self._post(self._client, request)
                else:
                    with httpx.Client(timeout=120, follow_redirects=False) as client:
                        response = self._post(client, request)
            except httpx.TransportError:
                if index + 1 < len(models):
                    continue
                raise NvidiaRequestError("NVIDIA request failed (transport/timeout)") from None
            if response.status_code != 200:
                if response.status_code in {500, 502, 503, 504} and index + 1 < len(models):
                    continue
                raise NvidiaRequestError(
                    f"NVIDIA request failed (HTTP {response.status_code})", response.status_code
                )
            try:
                payload = response.json()
                choice = payload["choices"][0]
                output = choice["message"]["content"]
                if choice.get("finish_reason") != "stop":
                    raise ValueError("Incomplete response")
                if not isinstance(output, str) or not output.strip() or len(output) > 64_000:
                    raise ValueError("Empty/oversized response")
            except (ValueError, KeyError, IndexError, TypeError):
                raise NvidiaRequestError(
                    "NVIDIA returned an incomplete or invalid response"
                ) from None
            self.last_model = model
            return output
        raise NvidiaRequestError("NVIDIA request failed")

    def _post(self, client, payload):
        return client.post(
            NVIDIA_URL,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "application/json",
            },
            json=payload,
        )
