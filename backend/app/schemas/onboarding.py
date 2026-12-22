from pydantic import BaseModel, ConfigDict

from app.schemas.assistant import AssistantCreate, AssistantRead
from app.schemas.organization import OrganizationCreate, OrganizationRead


class AssistantOnboardingCreate(BaseModel):
    organization: OrganizationCreate
    assistant: AssistantCreate


class AssistantOnboardingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    organization: OrganizationRead
    assistant: AssistantRead