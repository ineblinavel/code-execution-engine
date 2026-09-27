"""Celery tasks."""

import uuid

from sqlmodel import Session, select

from api.database import engine
from api.models import Problem, Submission, TestCase
from worker.celery_app import celery_app
from worker.judge import TestCaseData, judge_cpp


@celery_app.task(name="judge_submission")
def judge_submission(submission_id: str) -> str:
    with Session(engine) as session:
        submission = session.get(Submission, uuid.UUID(submission_id))
        if submission is None:
            return "missing"

        problem = session.get(Problem, submission.problem_id)
        cases = session.exec(select(TestCase).where(TestCase.problem_id == problem.id)).all()

        report = judge_cpp(
            submission.source_code,
            [TestCaseData(c.input, c.expected_output) for c in cases],
            problem.time_limit_ms,
            problem.memory_limit_mb,
        )

        submission.status = report.verdict.value
        submission.execution_time_ms = report.max_time_ms
        submission.compiler_message = report.compiler_message
        session.add(submission)
        session.commit()
        return submission.status
