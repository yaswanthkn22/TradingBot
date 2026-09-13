import uuid

from sqlalchemy.orm import Session

from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest
from app.security import create_access_token, verify_password


class InvalidCredentialsError(Exception):
    pass


class InactiveUserError(Exception):
    pass


class AuthenticationService:
    def __init__(self, db: Session):
        self.users = UserRepository(db)

    def authenticate(self, request: LoginRequest):
        email = request.email.strip().lower()
        user = self.users.get_by_email(email)

        if not user or not verify_password(request.password, user.password_hash):
            raise InvalidCredentialsError

        if user.status.value != "ACTIVE":
            raise InactiveUserError

        return user

    def issue_access_token(self, user_id: uuid.UUID) -> str:
        return create_access_token(user_id)

