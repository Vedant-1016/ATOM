from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMResult(BaseModel):
    model_used: str
    input_tokens: int = 0
    output_tokens: int = 0
    raw_text: str = ""


class LLMClient(ABC):
    """Provider-agnostic LLM interface supporting free/open-weight models and mock CI mode."""

    @abstractmethod
    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        tier: str = "primary",
    ) -> tuple[T, LLMResult]:
        raise NotImplementedError
