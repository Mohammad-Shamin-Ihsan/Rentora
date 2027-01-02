import asyncio
import os
import time

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import ChatMessage, ChatTask
from app.services.ai import get_ai_provider, AIMessage
from app.services.ai.response_guard import guard_response
from app.services.ai.system_prompt import SYSTEM_PROMPT
from app.services.ai.tools import get_tool_definitions, execute_tool_call


@celery_app.task(name="chat.ping_test")
def ping_test(message: str) -> str:
    print(f"[worker pid={os.getpid()}] starting — sleeping 20s to simulate a slow AI call...")
    time.sleep(20)
    print(f"[worker pid={os.getpid()}] finished")
    return f"worker received: {message}"


@celery_app.task(name="chat.run_chat_turn", bind=True, max_retries=3)
def run_chat_turn(self, task_id: str):
    db = SessionLocal()
    task = None
    try:
        # Atomic claim: only move queued -> processing once. If this task is
        # redelivered after already completing (acks_late + worker crash),
        # this UPDATE matches nothing and we return early instead of
        # re-answering and re-billing a slow AI call for no reason.
        claimed = (
            db.query(ChatTask)
            .filter(ChatTask.id == task_id, ChatTask.status == "queued")
            .update({"status": "processing"})
        )
        db.commit()
        if claimed == 0:
            return

        task = db.get(ChatTask, task_id)
        history = (
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == task.conversation_id)
            .order_by(ChatMessage.created_at)
            .all()
        )

        messages = [AIMessage(role="system", content=SYSTEM_PROMPT)]
        messages += [
            AIMessage(
                role=m.role,
                content=m.content,
                tool_calls=m.tool_calls if m.role == "assistant" else None,
                tool_call_id=m.tool_calls.get("tool_call_id") if m.role == "tool" and m.tool_calls else None,
            )
            for m in history
        ]

        provider = get_ai_provider()
        tools = get_tool_definitions()
        current_user = {"id": task.conversation.user_id}

        for _ in range(4):  # safety cap — never loop forever even if the model keeps requesting tools
            response = asyncio.run(provider.generate(messages, tools=tools))

            if not response.tool_calls:
                safe_content = guard_response(response.content)
                db.add(ChatMessage(conversation_id=task.conversation_id, role="assistant", content=safe_content))
                task.status = "completed"
                task.result = {"content": safe_content}
                db.commit()
                return

            messages.append(AIMessage(role="assistant", content=response.content, tool_calls=response.tool_calls))
            db.add(ChatMessage(
                conversation_id=task.conversation_id,
                role="assistant",
                content=response.content,
                tool_calls=response.tool_calls,
            ))

            for call in response.tool_calls:
                result = execute_tool_call(db, current_user, call["function"]["name"], call["function"]["arguments"])
                messages.append(AIMessage(role="tool", content=str(result), tool_call_id=call.get("id")))
                db.add(ChatMessage(
                    conversation_id=task.conversation_id,
                    role="tool",
                    content=str(result),
                    tool_calls={"tool_call_id": call.get("id")},
                ))

        task.status = "failed"
        task.error = "Exceeded tool-call loop limit"
        db.commit()
    except Exception as exc:
        if task is not None:
            task.status = "failed"
            task.error = str(exc)
            db.commit()
        raise
    finally:
        db.close()