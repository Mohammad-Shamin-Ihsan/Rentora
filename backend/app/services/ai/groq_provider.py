import json

import httpx
from app.config import settings
from app.utils.log_performer import log_performer
from .base import AIProvider, AIMessage, AIResponse


class GroqUnavailableError(Exception):
    """Raised when the Groq API can't be reached or returns an error."""


class GroqProvider(AIProvider):
    """Calls Groq's OpenAI-compatible chat completions endpoint.

    Tool call arguments travel on the wire as a JSON-encoded string (not an
    object), and every "tool" message must carry the tool_call_id of the call
    it answers -- both bridged here so the rest of the app can keep dealing in
    plain AIMessage/AIResponse dicts.
    """

    @log_performer
    async def generate(self, messages: list[AIMessage], tools: list[dict] | None = None) -> AIResponse:
        payload = {
            "model": settings.groq_model,
            "temperature": settings.groq_temperature,
            "max_tokens": settings.groq_max_output_tokens,
            "messages": [self._to_wire_message(m) for m in messages],
        }
        if tools:
            payload["tools"] = tools

        try:
            async with httpx.AsyncClient(timeout=settings.groq_request_timeout_seconds) as client:
                response = await client.post(
                    f"{settings.groq_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                    json=payload,
                )
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise GroqUnavailableError(
                f"AI model took longer than {settings.groq_request_timeout_seconds}s to respond"
            ) from exc
        except httpx.RequestError as exc:
            raise GroqUnavailableError("Could not reach the Groq API") from exc
        except httpx.HTTPStatusError as exc:
            raise GroqUnavailableError(f"AI model returned an error: {exc.response.status_code}") from exc

        data = response.json()
        message = data["choices"][0]["message"]
        usage = data.get("usage", {})

        return AIResponse(
            content=message.get("content") or "",
            tool_calls=(
                [self._from_wire_tool_call(c) for c in message["tool_calls"]]
                if message.get("tool_calls") else None
            ),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    @staticmethod
    def _to_wire_message(m: AIMessage) -> dict:
        wire = {"role": m.role, "content": m.content}
        if m.role == "assistant" and m.tool_calls:
            wire["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["function"]["name"],
                        "arguments": json.dumps(call["function"]["arguments"]),
                    },
                }
                for call in m.tool_calls
            ]
        if m.role == "tool":
            wire["tool_call_id"] = m.tool_call_id
        return wire

    @staticmethod
    def _from_wire_tool_call(call: dict) -> dict:
        return {
            "id": call["id"],
            "function": {
                "name": call["function"]["name"],
                "arguments": json.loads(call["function"]["arguments"]),
            },
        }
