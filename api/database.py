"""Database engine and session management."""

from collections.abc import Iterator

from sqlmodel import Session, create_engine

from api.config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a transactional session."""
    with Session(engine) as session:
        yield session
