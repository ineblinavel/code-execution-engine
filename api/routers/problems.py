import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from api.database import get_session
from api.models import Problem, TestCase
from api.schemas import ProblemCreate, ProblemRead

router = APIRouter(prefix="/problems", tags=["problems"])


@router.post("", response_model=ProblemRead, status_code=status.HTTP_201_CREATED)
def create_problem(payload: ProblemCreate, session: Session = Depends(get_session)) -> Problem:
    problem = Problem(**payload.model_dump(exclude={"test_cases"}))
    problem.test_cases = [TestCase(**case.model_dump()) for case in payload.test_cases]
    session.add(problem)
    session.commit()
    session.refresh(problem)
    return problem


@router.get("/{problem_id}", response_model=ProblemRead)
def get_problem(problem_id: uuid.UUID, session: Session = Depends(get_session)) -> Problem:
    problem = session.get(Problem, problem_id)
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found")
    return problem
