import httpx
from app.config import settings
from app.utils.log_performer import log_performer
from .base import AIProvider, AIMessage, AIResponse


class OllamaUnavailableError(Exception):
    """Raised when Ollama can't be reached or returns an error."""


class OllamaProvider(AIProvider):

    @log_performer
    async def generate(self, messages: list[AIMessage], tools: list[dict] | None = None) -> AIResponse:
        payload = {
            "model": settings.ollama_model,
            "stream": False,
            "think": settings.ollama_enable_thinking,
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    **({"tool_calls": m.tool_calls} if m.tool_calls else {}),
                }
                for m in messages
            ],
            "options": {
                "temperature": settings.ollama_temperature,
                "num_predict": settings.ollama_max_output_tokens,
                "num_ctx": settings.ollama_num_ctx,
            },
        }
        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(timeout=settings.ollama_request_timeout_seconds) as client:
                response = await client.post(f"{settings.ollama_base_url}/api/chat", json=payload)
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise OllamaUnavailableError(
                f"AI model took longer than {settings.ollama_request_timeout_seconds}s to respond"
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaUnavailableError("Could not reach the local AI model") from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaUnavailableError(f"AI model returned an error: {exc.response.status_code}") from exc

        data = response.json()
        return AIResponse(
            content=data["message"]["content"],
            tool_calls=data["message"].get("tool_calls"),
            prompt_tokens=data.get("prompt_eval_count"),
            completion_tokens=data.get("eval_count"),
        )