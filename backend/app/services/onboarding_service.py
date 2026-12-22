from sqlalchemy.orm import Session

from app.repositories.assistant_repository import AssistantRepository
from app.repositories.organization_repository import OrganizationRepository
from app.schemas.onboarding import AssistantOnboardingCreate


class OnboardingService:
    def __init__(self, db: Session):
        self.db = db
        self.organization_repository = OrganizationRepository(db)
        self.assistant_repository = AssistantRepository(db)

    def create_assistant_onboarding(self, *, user_id: int, payload: AssistantOnboardingCreate):
        organization = self.organization_repository.get_by_user_id(user_id)
        if organization is None:
            raise ValueError("Organization not found for this user")

        try:
            organization.name = payload.organization.name
            organization.description = payload.organization.description
            organization.industry = payload.organization.industry
            organization.company_website = payload.organization.company_website
            organization.company_logo = payload.organization.company_logo

            assistant = self.assistant_repository.get_by_organization_id(organization.id)
            if assistant is None:
                assistant = self.assistant_repository.create(
                    organization_id=organization.id,
                    name=payload.assistant.name,
                    welcome_message=payload.assistant.welcome_message,
                    system_prompt=payload.assistant.system_prompt,
                )
            else:
                assistant.name = payload.assistant.name
                assistant.welcome_message = payload.assistant.welcome_message
                assistant.system_prompt = payload.assistant.system_prompt

            self.db.commit()
            self.db.refresh(organization)
            self.db.refresh(assistant)
            return organization, assistant

        except Exception:
            self.db.rollback()
            raise