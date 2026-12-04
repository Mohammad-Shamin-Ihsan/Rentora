from functools import lru_cache
from .base import AIProvider, AIMessage, AIResponse
from .ollama_provider import OllamaProvider, OllamaUnavailableError
from . import (   # imported for their registration side-effect
    search_items_tool,
    get_item_details_tool,
    check_item_availability_tool,
    compare_items_tool,
    get_rental_application_status_tool,
    get_marketplace_information_tool,
)



@lru_cache
def get_ai_provider() -> AIProvider:
    return OllamaProvider()