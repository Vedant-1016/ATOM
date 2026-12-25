from __future__ import annotations

from app.core.config import get_settings
from app.integrations.llm.base import LLMClient
from app.integrations.llm.mock_client import MockLLMClient
from app.integrations.llm.openai_compat_client import OpenAICompatLLMClient


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.llm_mode == "openai_compat":
        return OpenAICompatLLMClient()
    return MockLLMClient()
