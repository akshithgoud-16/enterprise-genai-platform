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


class AssistantQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1, max_length=4000)
    limit: int = Field(default=5, ge=1, le=20)


class RetrievedChunk(BaseModel):
    content: str
    document_id: int
    chunk_index: int
    similarity: float


class AssistantQueryResponse(BaseModel):
    chunks: list[RetrievedChunk]