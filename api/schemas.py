"""Request and response schemas exposed by the HTTP API."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TestCaseCreate(BaseModel):
    input: str = ""
    expected_output: str
    is_sample: bool = False


class ProblemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str
    time_limit_ms: int = Field(default=1000, gt=0, le=10_000)
    memory_limit_mb: int = Field(default=64, gt=0, le=512)
    test_cases: list[TestCaseCreate] = Field(min_length=1)


class ProblemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    time_limit_ms: int
    memory_limit_mb: int
    created_at: datetime


class SubmissionCreate(BaseModel):
    problem_id: uuid.UUID
    language: str
    source_code: str = Field(min_length=1, max_length=64_000)


class SubmissionCreated(BaseModel):
    id: uuid.UUID
    status: str


class SubmissionResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    verdict: str
    time_ms: int


class SubmissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    problem_id: uuid.UUID
    language: str
    status: str
    execution_time_ms: int | None
    memory_used_kb: int | None
    compiler_message: str | None
    submitted_at: datetime
    results: list[SubmissionResultRead] = []
