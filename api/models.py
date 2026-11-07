"""Persistence models (SQLModel tables)."""

import uuid
from datetime import datetime, timezone

from sqlmodel import Field, Relationship, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    username: str = Field(index=True, unique=True, max_length=50)
    email: str = Field(unique=True, max_length=255)
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)

    submissions: list["Submission"] = Relationship(back_populates="user")


class Problem(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    title: str = Field(max_length=200)
    description: str
    time_limit_ms: int = Field(default=1000, gt=0)
    memory_limit_mb: int = Field(default=64, gt=0)
    created_at: datetime = Field(default_factory=utcnow)

    test_cases: list["TestCase"] = Relationship(back_populates="problem")
    submissions: list["Submission"] = Relationship(back_populates="problem")


class TestCase(SQLModel, table=True):
    __tablename__ = "test_case"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    problem_id: uuid.UUID = Field(foreign_key="problem.id", index=True)
    input: str
    expected_output: str
    is_sample: bool = False

    problem: Problem = Relationship(back_populates="test_cases")


class Submission(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    problem_id: uuid.UUID = Field(foreign_key="problem.id", index=True)
    language: str = Field(max_length=20)
    source_code: str
    status: str = Field(default="PENDING", max_length=10)
    execution_time_ms: int | None = None
    memory_used_kb: int | None = None
    compiler_message: str | None = None
    submitted_at: datetime = Field(default_factory=utcnow)

    user: User | None = Relationship(back_populates="submissions")
    problem: Problem = Relationship(back_populates="submissions")
    results: list["SubmissionResult"] = Relationship(
        back_populates="submission",
        sa_relationship_kwargs={"order_by": "SubmissionResult.position"},
    )


class SubmissionResult(SQLModel, table=True):
    """Outcome of a submission on a single test case."""

    __tablename__ = "submission_result"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    submission_id: uuid.UUID = Field(foreign_key="submission.id", index=True)
    position: int
    verdict: str = Field(max_length=10)
    time_ms: int

    submission: Submission = Relationship(back_populates="results")
