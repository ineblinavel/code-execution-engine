from api.models import Problem, Submission
from api.models import TestCase as CaseModel
from worker import tasks
from worker.judge import CaseResult, JudgeReport
from worker.verdict import Verdict


def _seed(session) -> Submission:
    problem = Problem(title="Echo", description="", time_limit_ms=1000)
    problem.test_cases = [CaseModel(input="1", expected_output="1")]
    submission = Submission(problem=problem, language="cpp", source_code="int main(){}")
    session.add(submission)
    session.commit()
    return submission


def test_task_stores_verdict(monkeypatch, session):
    submission = _seed(session)
    monkeypatch.setattr(tasks, "engine", session.get_bind())
    report = JudgeReport(
        Verdict.ACCEPTED, max_time_ms=12, case_results=[CaseResult(Verdict.ACCEPTED, 12)]
    )
    monkeypatch.setattr(tasks, "judge", lambda *a, **k: report)

    assert tasks.judge_submission(str(submission.id)) == "AC"
    session.refresh(submission)
    assert submission.execution_time_ms == 12
    assert [(r.position, r.verdict, r.time_ms) for r in submission.results] == [(0, "AC", 12)]


def test_task_marks_internal_error_when_judging_crashes(monkeypatch, session):
    submission = _seed(session)
    monkeypatch.setattr(tasks, "engine", session.get_bind())

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(tasks, "judge", boom)

    assert tasks.judge_submission(str(submission.id)) == "IE"
    session.refresh(submission)
    assert submission.status == "IE"
