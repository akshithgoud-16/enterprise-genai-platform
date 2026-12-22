from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assistant import Assistant


class AssistantRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, assistant_id: int) -> Assistant | None:
        return self.db.get(Assistant, assistant_id)

    def get_by_organization_id(self, organization_id: int) -> Assistant | None:
        statement = select(Assistant).where(Assistant.organization_id == organization_id)
        return self.db.scalar(statement)

    def create(self, *, organization_id: int, name: str, welcome_message: str, system_prompt: str | None = None) -> Assistant:
        assistant = Assistant(
            organization_id=organization_id,
            name=name,
            welcome_message=welcome_message,
            system_prompt=system_prompt,
        )
        self.db.add(assistant)
        self.db.flush()
        return assistant