from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from api.database import get_session

router = APIRouter(tags=["health"])


@router.get("/health")
def health(response: Response, session: Session = Depends(get_session)) -> dict[str, str]:
    try:
        session.exec(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}
