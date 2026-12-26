from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.assistant import (
    AssistantQuery,
    AssistantQueryResponse,
    AssistantRead,
)
from app.services.assistant_retrieval_service import AssistantRetrievalService

router = APIRouter(prefix="/assistants", tags=["Assistants"])


@router.get("/me", response_model=AssistantRead)
def get_my_assistant(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization = OrganizationRepository(db).get_by_user_id(current_user.id)
    assistant = (
        AssistantRepository(db).get_by_organization_id(organization.id)
        if organization is not None
        else None
    )
    if assistant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant not found")
    return assistant


@router.post("/{assistant_id}/query", response_model=AssistantQueryResponse)
def query_assistant(
    assistant_id: int,
    payload: AssistantQuery,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization = OrganizationRepository(db).get_by_user_id(current_user.id)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant not found")

    assistant = AssistantRepository(db).get_by_id(assistant_id)
    if assistant is None or assistant.organization_id != organization.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant not found")

    chunks = AssistantRetrievalService(db).retrieve(
        question=payload.question,
        organization_id=organization.id,
        assistant_id=assistant.id,
        limit=payload.limit,
    )
    return {"chunks": chunks}