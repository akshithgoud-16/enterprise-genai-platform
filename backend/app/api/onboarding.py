from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.schemas.onboarding import AssistantOnboardingCreate, AssistantOnboardingRead
from app.services.onboarding_service import OnboardingService

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])


@router.post("/assistant", response_model=AssistantOnboardingRead, status_code=status.HTTP_201_CREATED)
def create_assistant_onboarding(
    payload: AssistantOnboardingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = OnboardingService(db)

    try:
        organization, assistant = service.create_assistant_onboarding(
            user_id=current_user.id,
            payload=payload,
        )
        return {
            "organization": organization,
            "assistant": assistant,
        }

    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc