import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from api.config import Settings, get_settings
from api.database import get_session
from api.models import Problem, Submission
from api.schemas import SubmissionCreate, SubmissionCreated, SubmissionRead
from worker.tasks import judge_submission

router = APIRouter(prefix="/submissions", tags=["submissions"])


@router.post("", response_model=SubmissionCreated, status_code=status.HTTP_202_ACCEPTED)
def create_submission(
    payload: SubmissionCreate,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Submission:
    if payload.language not in settings.supported_languages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported language '{payload.language}'",
        )

    if session.get(Problem, payload.problem_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found")

    submission = Submission(**payload.model_dump())
    session.add(submission)
    session.commit()
    session.refresh(submission)

    judge_submission.delay(str(submission.id))
    return submission


@router.get("/{submission_id}", response_model=SubmissionRead)
def get_submission(submission_id: uuid.UUID, session: Session = Depends(get_session)) -> Submission:
    submission = session.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found")
    return submission
