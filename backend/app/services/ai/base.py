from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AIMessage:
    role: str       # "system", "user", "assistant", or "tool"
    content: str
    tool_calls: list[dict] | None = None   # set only when echoing back an assistant message that requested tools
    tool_call_id: str | None = None        # set only on a "tool" message, to say which call it's answering

@dataclass
class AIResponse:
    content: str                       # the actual reply text
    tool_calls: list[dict] | None = None   # set when the model wants to call a tool instead of answering
    prompt_tokens: int | None = None   # how much we sent in (for later metrics)
    completion_tokens: int | None = None  # how much it generated


class AIProvider(ABC):
    """Any AI backend (Groq today, maybe something else later) must look like this."""

    @abstractmethod
    async def generate(self, messages: list[AIMessage], tools: list[dict] | None = None) -> AIResponse:
         ...




"""
    @dataclass is a Python decorator that automatically generates common methods
    like `__init__()`, `__repr__()`, and `__eq__()` for a class.
    It reduces boilerplate code, making classes cleaner and easier to maintain.
    It is especially useful for classes primarily designed to store data.
"""

'''
`@abstractmethod` is a decorator from Python's `abc` module used to define methods that must be implemented by child classes.
 It helps enforce a common structure across subclasses. A class containing abstract methods cannot be instantiated until all 
 its abstract methods are implemented.
'''
