import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from api.database import get_session
from api.main import app


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def enqueued(monkeypatch):
    """Capture enqueued judge tasks instead of sending them to Redis."""
    calls: list[str] = []
    monkeypatch.setattr(
        "api.routers.submissions.judge_submission.delay", lambda sid: calls.append(sid)
    )
    return calls


@pytest.fixture
def client(session, enqueued):
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()
