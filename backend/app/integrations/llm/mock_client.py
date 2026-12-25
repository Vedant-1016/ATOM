from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

from app.integrations.llm.base import LLMClient, LLMResult

T = TypeVar("T", bound=BaseModel)


class MockLLMClient(LLMClient):
    """Deterministic offline LLM client for CI and zero-dependency dev mode."""

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: str = "primary",
    ) -> tuple[T, LLMResult]:
        # Callers provide deterministic heuristic fallback when llm_mode == "mock".
        result = LLMResult(
            model_used=f"mock-deterministic-{tier}",
            input_tokens=max(1, len(user_prompt) // 4),
            output_tokens=0,
            raw_text="",
        )
        return response_model.model_construct(), result
