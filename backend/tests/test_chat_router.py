from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.models import ChatMessage, ChatTask


async def test_create_conversation_scoped_to_caller(client, auth_headers, db, test_user_id):
    resp = await client.post("/api/chat/conversations", headers=auth_headers)
    assert resp.status_code == 201

    conv_id = resp.json()["conversation_id"]
    from app.models import Conversation
    conv = db.get(Conversation, conv_id)
    assert conv.user_id == test_user_id

    db.query(Conversation).filter(Conversation.id == conv_id).delete()
    db.commit()


async def test_send_message_queues_without_calling_the_model(client, auth_headers, conversation, db, monkeypatch):
    # The real send -- unit-testing this endpoint shouldn't require a live model
    # or a running Celery worker; it should only prove the right rows were
    # written and the task was handed off.
    delays = []
    monkeypatch.setattr(
        "app.routers.chat.run_chat_turn.delay",
        lambda task_id: delays.append(task_id),
    )

    resp = await client.post(
        f"/api/chat/conversations/{conversation}/messages",
        headers=auth_headers,
        json={"content": "Find me a camera to rent."},
    )
    assert resp.status_code == 202
    body = resp.json()
    assert len(delays) == 1
    assert delays[0] == str(body["task_id"])

    message = db.get(ChatMessage, body["message_id"])
    assert message.role == "user"
    assert message.content == "Find me a camera to rent."

    task = db.get(ChatTask, body["task_id"])
    assert task.status == "queued"
    assert task.message_id == message.id


async def test_send_message_rejects_other_users_conversation(client, db):
    # A second real seeded account, distinct from the fixture's customer@rentora.com.
    resp = await client.post(
        "/api/auth/login",
        json={"email": "nusrat.jahan@example.com", "password": "password123"},
    )
    other_headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    from app.models import Conversation, Profile
    customer = db.query(Profile).filter(Profile.email == "customer@rentora.com").first()
    conv = Conversation(user_id=customer.id)
    db.add(conv)
    db.commit()
    conv_id = conv.id

    resp = await client.post(
        f"/api/chat/conversations/{conv_id}/messages",
        headers=other_headers,
        json={"content": "Can I see this?"},
    )
    assert resp.status_code == 404

    db.query(Conversation).filter(Conversation.id == conv_id).delete()
    db.commit()


async def test_get_task_rejects_other_users_task(client, auth_headers, conversation, db):
    task = ChatTask(conversation_id=conversation, message_id=_make_user_message(db, conversation), status="queued")
    db.add(task)
    db.commit()

    resp = await client.post(
        "/api/auth/login",
        json={"email": "arif.rahman@example.com", "password": "password123"},
    )
    other_headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    resp = await client.get(f"/api/chat/tasks/{task.id}", headers=other_headers)
    assert resp.status_code == 404


async def test_stale_processing_task_is_marked_failed(client, auth_headers, conversation, db):
    task = ChatTask(conversation_id=conversation, message_id=_make_user_message(db, conversation), status="processing")
    db.add(task)
    db.commit()
    task_id = task.id

    stale_time = datetime.now(timezone.utc) - timedelta(minutes=20)
    db.execute(update(ChatTask).where(ChatTask.id == task_id).values(updated_at=stale_time))
    db.commit()

    resp = await client.get(f"/api/chat/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "failed"
    assert "try sending your message again" in body["error"]


async def test_recently_processing_task_is_left_alone(client, auth_headers, conversation, db):
    task = ChatTask(conversation_id=conversation, message_id=_make_user_message(db, conversation), status="processing")
    db.add(task)
    db.commit()
    task_id = task.id

    resp = await client.get(f"/api/chat/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "processing"


def _make_user_message(db, conversation_id) -> str:
    message = ChatMessage(conversation_id=conversation_id, role="user", content="test message")
    db.add(message)
    db.flush()
    db.commit()
    return message.id
