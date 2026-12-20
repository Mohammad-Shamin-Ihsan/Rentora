from app.models import ChatMessage, ChatTask
from app.services.ai.base import AIResponse
from app.tasks import run_chat_turn


class FakeProvider:
    """Returns one canned AIResponse per call, in order -- no network, no model."""

    def __init__(self, responses: list[AIResponse]):
        self._responses = list(responses)
        self.call_count = 0

    async def generate(self, messages, tools=None):
        self.call_count += 1
        return self._responses.pop(0)


def _make_task(db, conversation_id, content="Find me a camera to rent.") -> ChatTask:
    message = ChatMessage(conversation_id=conversation_id, role="user", content=content)
    db.add(message)
    db.flush()
    task = ChatTask(conversation_id=conversation_id, message_id=message.id, status="queued")
    db.add(task)
    db.commit()
    return task


def test_run_chat_turn_completes_and_persists_answer(db, conversation, monkeypatch):
    fake = FakeProvider([AIResponse(content="Here are some cameras to rent.", tool_calls=None)])
    monkeypatch.setattr("app.tasks.get_ai_provider", lambda: fake)

    task = _make_task(db, conversation)
    run_chat_turn.apply(args=(str(task.id),))

    db.refresh(task)
    assert task.status == "completed"
    assert task.result == {"content": "Here are some cameras to rent."}
    assert fake.call_count == 1

    assistant_messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation, ChatMessage.role == "assistant")
        .all()
    )
    assert len(assistant_messages) == 1
    assert assistant_messages[0].content == "Here are some cameras to rent."


def test_run_chat_turn_skips_an_already_completed_task(db, conversation, monkeypatch):
    # The idempotency guard: a redelivered task that already finished must be a
    # no-op, not a re-answer (Phase 3/13's acks_late correctness contract).
    fake = FakeProvider([AIResponse(content="should never be used", tool_calls=None)])
    monkeypatch.setattr("app.tasks.get_ai_provider", lambda: fake)

    task = _make_task(db, conversation)
    task.status = "completed"
    task.result = {"content": "already answered"}
    db.commit()

    run_chat_turn.apply(args=(str(task.id),))

    assert fake.call_count == 0
    db.refresh(task)
    assert task.result == {"content": "already answered"}


def test_run_chat_turn_applies_the_response_guard(db, conversation, monkeypatch):
    fake = FakeProvider([AIResponse(
        content="This item is free and no payment is required.",
        tool_calls=None,
    )])
    monkeypatch.setattr("app.tasks.get_ai_provider", lambda: fake)

    task = _make_task(db, conversation)
    run_chat_turn.apply(args=(str(task.id),))

    db.refresh(task)
    assert task.status == "completed"
    assert "free" not in task.result["content"].lower()
    assert "can't confirm" in task.result["content"].lower()
