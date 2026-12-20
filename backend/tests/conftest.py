"""
These tests run against the real dev Postgres DB (same one every other phase
of this project has used) -- there's no separate test DB or mocked session.
What they DO mock is the AI provider (Ollama), since that's slow and
non-deterministic; Phase 12's eval suite already covers real-model behavior.
Each test cleans up the rows it creates.
"""
import pytest
from httpx import ASGITransport, AsyncClient

from app.database import SessionLocal
from app.main import app
from app.models import Conversation, Profile


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def auth_headers(client):
    resp = await client.post(
        "/api/auth/login",
        json={"email": "customer@rentora.com", "password": "customer123"},
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_user_id(db):
    profile = db.query(Profile).filter(Profile.email == "customer@rentora.com").first()
    return profile.id


@pytest.fixture
def conversation(db, test_user_id):
    """A throwaway conversation, deleted (cascading to its messages/tasks) afterward."""
    conv = Conversation(user_id=test_user_id)
    db.add(conv)
    db.commit()
    conv_id = conv.id
    yield conv_id
    db.query(Conversation).filter(Conversation.id == conv_id).delete()
    db.commit()
