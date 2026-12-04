from functools import lru_cache
from .base import AIProvider, AIMessage, AIResponse
from .ollama_provider import OllamaProvider, OllamaUnavailableError


@lru_cache
def get_ai_provider() -> AIProvider:
    return OllamaProvider()