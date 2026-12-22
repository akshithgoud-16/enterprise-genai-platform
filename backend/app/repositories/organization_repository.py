from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Organization


class OrganizationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_user_id(self, user_id: int) -> Organization | None:
        statement = select(Organization).where(Organization.user_id == user_id)
        return self.db.scalar(statement)

    def create(self, *, user_id: int, name: str, description: str, industry: str | None = None, company_website: str | None = None, company_logo: str | None = None) -> Organization:
        organization = Organization(
            user_id=user_id,
            name=name,
            description=description,
            industry=industry,
            company_website=company_website,
            company_logo=company_logo,
        )
        self.db.add(organization)
        self.db.flush()
        return organization