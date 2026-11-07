"""Celery tasks."""

import logging
import uuid

from sqlmodel import Session, select

from api.database import engine
from api.models import Problem, Submission, SubmissionResult, TestCase
from worker.celery_app import celery_app
from worker.judge import TestCaseData, judge
from worker.verdict import Verdict

logger = logging.getLogger(__name__)


@celery_app.task(name="judge_submission")
def judge_submission(submission_id: str) -> str:
    with Session(engine) as session:
        submission = session.get(Submission, uuid.UUID(submission_id))
        if submission is None:
            logger.warning("Submission %s not found", submission_id)
            return "missing"

        try:
            _judge(session, submission)
        except Exception:
            logger.exception("Judging submission %s failed", submission_id)
            session.rollback()
            submission.status = Verdict.INTERNAL_ERROR.value

        session.add(submission)
        session.commit()
        return submission.status


def _judge(session: Session, submission: Submission) -> None:
    problem = session.get(Problem, submission.problem_id)
    cases = session.exec(select(TestCase).where(TestCase.problem_id == problem.id)).all()

    report = judge(
        submission.language,
        submission.source_code,
        [TestCaseData(c.input, c.expected_output) for c in cases],
        problem.time_limit_ms,
        problem.memory_limit_mb,
    )

    submission.status = report.verdict.value
    submission.execution_time_ms = report.max_time_ms
    submission.compiler_message = report.compiler_message
    submission.results = [
        SubmissionResult(position=i, verdict=case.verdict.value, time_ms=case.time_ms)
        for i, case in enumerate(report.case_results)
    ]
