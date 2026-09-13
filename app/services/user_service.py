import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories.user_repository import UserRepository
from app.schemas.auth import RegistrationRequest
from app.security import hash_password


class EmailAlreadyRegisteredError(Exception):
    pass


class UserService:
    def __init__(self, db: Session):
        self.users = UserRepository(db)

    def create_user(self, request: RegistrationRequest):
        email = request.email.strip().lower()
        if self.users.get_by_email(email):
            raise EmailAlreadyRegisteredError

        try:
            return self.users.create(email, hash_password(request.password))
        except IntegrityError as exc:
            err_str = str(exc).lower()
            if "unique" in err_str:
                raise EmailAlreadyRegisteredError from exc
            raise exc

    def get_by_id(self, user_id: uuid.UUID):
        return self.users.get_by_id(user_id)

