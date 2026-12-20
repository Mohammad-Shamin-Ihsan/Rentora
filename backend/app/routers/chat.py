from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import Conversation, ChatMessage, ChatTask
from app.tasks import run_chat_turn

router = APIRouter()

# Celery's redis broker does not reliably redeliver a task whose worker died
# mid-run (confirmed in Phase 13 testing: the default redis visibility_timeout
# is 3600s, and even past that deadline redelivery wasn't observed within
# several minutes) -- without this, a crashed task leaves ChatTask stuck at
# "processing" forever and the user stuck on "Thinking..." with no way out.
# Generously above the worst case (up to 4 tool-loop iterations at up to
# ollama_request_timeout_seconds each).
STALE_PROCESSING_THRESHOLD = timedelta(minutes=15)


class SendMessageRequest(BaseModel):
    content: str


@router.post("/conversations", status_code=201)
def create_conversation(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    conversation = Conversation(user_id=current_user["id"])
    db.add(conversation)
    db.commit()
    return {"conversation_id": conversation.id}


@router.post("/conversations/{conversation_id}/messages", status_code=202)
def send_message(
    conversation_id: UUID,
    body: SendMessageRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != current_user["id"]:
        raise HTTPException(status_code=404, detail="Conversation not found")

    message = ChatMessage(conversation_id=conversation_id, role="user", content=body.content)
    db.add(message)
    db.flush()  # need message.id before the task can reference it

    task = ChatTask(conversation_id=conversation_id, message_id=message.id, status="queued")
    db.add(task)
    db.flush()
    task_id = task.id
    db.commit()

    run_chat_turn.delay(str(task_id))
    return {"task_id": task_id, "message_id": message.id}


@router.get("/tasks/{task_id}")
def get_task(task_id: UUID, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.get(ChatTask, task_id)
    if task is None or task.conversation.user_id != current_user["id"]:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status == "processing" and datetime.now(timezone.utc) - task.updated_at > STALE_PROCESSING_THRESHOLD:
        task.status = "failed"
        task.error = "This request was interrupted and never completed. Please try sending your message again."
        db.commit()

    return {"status": task.status, "result": task.result, "error": task.error}
