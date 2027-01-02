import asyncio
import json

from app.database import SessionLocal
from app.services.ai import get_ai_provider, AIMessage
from app.services.ai.tools import get_tool_definitions, execute_tool_call
from app.services.ai.system_prompt import SYSTEM_PROMPT


async def main():
    db = SessionLocal()
    provider = get_ai_provider()
    tools = get_tool_definitions()

    messages = [
        AIMessage(role="system", content=SYSTEM_PROMPT),
        AIMessage(role="user", content="Find me a camera to rent, then tell me more about the first one.")
    ]

    for _ in range(4):   # safety cap — never loop forever even if the model keeps requesting tools
        response = await provider.generate(messages, tools=tools)

        if not response.tool_calls:
            print("\nFINAL ANSWER:\n", response.content)
            break

        messages.append(AIMessage(role="assistant", content=response.content, tool_calls=response.tool_calls))

        for call in response.tool_calls:
            name = call["function"]["name"]
            args = call["function"]["arguments"]
            print(f"\n[model requested tool] {name}({args})")

            result = execute_tool_call(db, current_user={}, name=name, raw_arguments=args)
            print(f"[tool result] {json.dumps(result, default=str)[:300]}")

            messages.append(AIMessage(role="tool", content=json.dumps(result, default=str), tool_call_id=call.get("id")))

    db.close()


asyncio.run(main())