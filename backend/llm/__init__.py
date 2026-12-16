"""LLM Provider & Prompt orchestration for Office-Agent Studio."""

from backend.llm.prompts import build_system_prompt
from backend.llm.provider import (
    BaseLLMProvider,
    DemoRuleProvider,
    OpenAICompatibleProvider,
    StreamChunk,
    create_provider,
)

__all__ = [
    "BaseLLMProvider",
    "DemoRuleProvider",
    "OpenAICompatibleProvider",
    "StreamChunk",
    "build_system_prompt",
    "create_provider",
]
