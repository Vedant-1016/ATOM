from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import AtomError
from app.integrations.llm.base import LLMClient, LLMResult

T = TypeVar("T", bound=BaseModel)


class OpenAICompatLLMClient(LLMClient):
    """Works with Ollama, Groq, OpenRouter (:free models), Cloudflare Workers AI, vLLM, etc."""

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key
        self.model_primary = settings.llm_model_primary
        self.model_light = settings.llm_model_light
        self.timeout = settings.llm_timeout_seconds

    def _model_for_tier(self, tier: str) -> str:
        return self.model_light if tier == "light" else self.model_primary

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: str = "primary",
    ) -> tuple[T, LLMResult]:
        model = self._model_for_tier(tier)
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        payload = {
            "model": model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"{system_prompt}\n\n"
                        "Return ONLY valid JSON conforming strictly to this JSON Schema:\n"
                        f"{schema_json}"
                    ),
                },
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AtomError(
                f"Open-source LLM endpoint request failed: {exc}",
                code="llm_unavailable",
                status_code=503,
            ) from exc

        data = response.json()
        raw_text = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        try:
            parsed = response_model.model_validate_json(raw_text)
        except Exception as exc:
            raise AtomError(
                f"LLM response failed schema validation: {exc}",
                code="llm_schema_error",
                status_code=502,
            ) from exc

        return parsed, LLMResult(
            model_used=data.get("model", model),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            raw_text=raw_text,
        )
