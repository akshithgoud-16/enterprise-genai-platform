from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.assistant import Assistant
from app.models.organization import Organization
from app.models.user import User
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import UserRegister


class DuplicateEmailError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.organizations = OrganizationRepository(db)
        self.assistants = AssistantRepository(db)

    def register(self, payload: UserRegister) -> User:
        email = str(payload.email).lower()
        if self.users.get_by_email(email) is not None:
            raise DuplicateEmailError("An account with this email already exists")

        try:
            user = self.users.create(
                name=payload.name.strip(),
                email=email,
                password_hash=hash_password(payload.password.get_secret_value()),
            )
            organization = self.organizations.create(
                user_id=user.id,
                name=f"{payload.name.strip()}'s Organization",
                description=f"Organization for {payload.name.strip()}",
            )
            self.assistants.create(
                organization_id=organization.id,
                name=f"{payload.name.strip()}'s Assistant",
                welcome_message="How can I help you today?",
            )
            self.db.commit()
            self.db.refresh(user)
            return user
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateEmailError("An account with this email already exists") from exc
        except Exception:
            self.db.rollback()
            raise

    def authenticate(self, email: str, password: str) -> User:
        user = self.users.get_by_email(email.lower())
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("Invalid email or password")
        return user