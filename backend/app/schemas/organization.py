from pydantic import BaseModel, ConfigDict, Field


class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    industry: str | None = Field(default=None, max_length=120)
    company_website: str | None = Field(default=None, max_length=255)
    company_logo: str | None = Field(default=None, max_length=512)


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str
    industry: str | None = None
    company_website: str | None = None
    company_logo: str | None = None