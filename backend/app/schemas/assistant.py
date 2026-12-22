from pydantic import BaseModel, ConfigDict, Field


class AssistantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    welcome_message: str = Field(..., min_length=1, max_length=500)
    system_prompt: str | None = None


class AssistantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    name: str
    welcome_message: str
    system_prompt: str | None = None
    status: str