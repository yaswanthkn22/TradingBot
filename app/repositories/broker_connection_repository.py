from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import BrokerCode, BrokerStatus, TokenStatus
from app.models.broker_connection import BrokerConnection


class BrokerConnectionRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, connection_id: uuid.UUID) -> BrokerConnection | None:
        return self.db.get(BrokerConnection, connection_id)

    def get_by_user_id(self, user_id: uuid.UUID) -> list[BrokerConnection]:
        stmt = select(BrokerConnection).where(BrokerConnection.user_id == user_id)
        return list(self.db.scalars(stmt).all())

    def get_primary_connection(self, user_id: uuid.UUID) -> BrokerConnection | None:
        stmt = (
            select(BrokerConnection)
            .where(BrokerConnection.user_id == user_id)
            .order_by(BrokerConnection.created_at.desc())
        )
        return self.db.scalar(stmt)

    def get_any_valid_connection(self) -> BrokerConnection | None:
        stmt = (
            select(BrokerConnection)
            .where(BrokerConnection.token_status == TokenStatus.VALID)
            .order_by(BrokerConnection.updated_at.desc())
        )
        return self.db.scalar(stmt)

    def create(
        self,
        user_id: uuid.UUID,
        broker_user_id: str,
        encrypted_api_key_ref: str,
        encrypted_api_secret_ref: str,
        broker_code: BrokerCode = BrokerCode.ZERODHA,
    ) -> BrokerConnection:
        conn = BrokerConnection(
            user_id=user_id,
            broker_user_id=broker_user_id,
            encrypted_api_key_ref=encrypted_api_key_ref,
            encrypted_api_secret_ref=encrypted_api_secret_ref,
            broker_code=broker_code,
            token_status=TokenStatus.EXPIRED,
            broker_status=BrokerStatus.UNAVAILABLE,
        )
        self.db.add(conn)
        self.db.commit()
        self.db.refresh(conn)
        return conn

    def update_access_token(
        self,
        connection_id: uuid.UUID,
        encrypted_access_token_ref: str,
        token_expires_at: datetime,
    ) -> BrokerConnection | None:
        conn = self.get_by_id(connection_id)
        if conn:
            conn.encrypted_access_token_ref = encrypted_access_token_ref
            conn.token_expires_at = token_expires_at
            conn.token_status = TokenStatus.VALID
            conn.broker_status = BrokerStatus.CONNECTED
            conn.last_validated_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(conn)
        return conn

    def mark_disconnected(self, connection_id: uuid.UUID) -> BrokerConnection | None:
        conn = self.get_by_id(connection_id)
        if conn:
            conn.token_status = TokenStatus.EXPIRED
            conn.broker_status = BrokerStatus.UNAVAILABLE
            conn.encrypted_access_token_ref = ""
            self.db.commit()
            self.db.refresh(conn)
        return conn

