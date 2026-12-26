from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.embeddings.embedding_service import EmbeddingError
from app.models.user import User
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.assistant import (
    AssistantAnswerResponse,
    AssistantQuery,
    AssistantQueryResponse,
    AssistantRead,
)
from app.services.assistant_answer_service import AssistantAnswerService
from app.services.assistant_retrieval_service import AssistantRetrievalService
from app.services.llm_service import (
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMUnavailableError,
)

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


@router.post("/{assistant_id}/answer", response_model=AssistantAnswerResponse)
def answer_assistant(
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

    try:
        return AssistantAnswerService(db).answer(
            question=payload.question,
            organization_id=organization.id,
            assistant_id=assistant.id,
            limit=payload.limit,
        )
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LLMRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
            headers={"X-LLM-Failure-Code": exc.failure_code},
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except EmbeddingError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The Gemini service is temporarily unavailable.",
        ) from None