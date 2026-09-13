from datetime import datetime, time, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.domain.enums import BrokerCode, BrokerStatus, RunMode, TokenStatus
from app.gateways.broker_gateway_factory import BrokerGatewayFactory
from app.models.broker_connection import BrokerConnection
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.security import decrypt_credential, encrypt_credential


class BrokerConnectionService:
    def __init__(self, db: Session):
        self.db = db
        self.connections = BrokerConnectionRepository(db)

    def save_or_update_connection(
        self,
        user_id: uuid.UUID,
        broker_user_id: str,
        api_key: str,
        api_secret: str,
        broker_code: BrokerCode = BrokerCode.ZERODHA,
    ) -> BrokerConnection:
        existing = self.connections.get_primary_connection(user_id)
        enc_key = encrypt_credential(api_key.strip())
        enc_secret = encrypt_credential(api_secret.strip())

        if existing and existing.broker_code == broker_code:
            existing.broker_user_id = broker_user_id.strip()
            existing.encrypted_api_key_ref = enc_key
            existing.encrypted_api_secret_ref = enc_secret
            existing.token_status = TokenStatus.EXPIRED
            existing.broker_status = BrokerStatus.UNAVAILABLE
            existing.encrypted_access_token_ref = ""
            self.db.commit()
            self.db.refresh(existing)
            return existing

        return self.connections.create(
            user_id=user_id,
            broker_user_id=broker_user_id.strip(),
            encrypted_api_key_ref=enc_key,
            encrypted_api_secret_ref=enc_secret,
            broker_code=broker_code,
        )

    def get_login_url(self, connection_id: uuid.UUID) -> str:
        conn = self.connections.get_by_id(connection_id)
        if not conn:
            raise ValueError("Broker connection not found")
        gateway = BrokerGatewayFactory.get(
            conn.broker_code, RunMode.LIVE, connection=conn
        )
        return gateway.get_login_url()

    def complete_token_exchange(
        self, connection_id: uuid.UUID, request_token: str
    ) -> BrokerConnection:
        conn = self.connections.get_by_id(connection_id)
        if not conn:
            raise ValueError("Broker connection not found")

        gateway = BrokerGatewayFactory.get(
            conn.broker_code, RunMode.LIVE, connection=conn
        )
        session_data = gateway.exchange_request_token(request_token)
        access_token = session_data.get("access_token")
        if not access_token:
            raise ValueError("Failed to obtain access token from broker")

        # Zerodha tokens expire at 6 AM next day
        now = datetime.now(timezone.utc)
        tomorrow = now.date() + timedelta(days=1)
        expires_at = datetime.combine(tomorrow, time(6, 0), tzinfo=timezone.utc)

        enc_token = encrypt_credential(access_token)
        return self.connections.update_access_token(
            connection_id=connection_id,
            encrypted_access_token_ref=enc_token,
            token_expires_at=expires_at,
        )

    def validate_connection(self, connection_id: uuid.UUID) -> bool:
        conn = self.connections.get_by_id(connection_id)
        if not conn:
            return False

        now = datetime.now(timezone.utc)
        if not conn.token_expires_at or conn.token_expires_at <= now:
            self.connections.mark_disconnected(connection_id)
            return False

        if not conn.encrypted_access_token_ref:
            return False

        try:
            gateway = BrokerGatewayFactory.get(
                conn.broker_code, RunMode.LIVE, connection=conn
            )
            is_valid = gateway.validate_connection()
            if is_valid:
                conn.broker_status = BrokerStatus.CONNECTED
                conn.token_status = TokenStatus.VALID
                conn.last_validated_at = now
            else:
                conn.broker_status = BrokerStatus.UNAVAILABLE
            self.db.commit()
            return is_valid
        except Exception:
            conn.broker_status = BrokerStatus.UNAVAILABLE
            self.db.commit()
            return False

    def disconnect(self, connection_id: uuid.UUID) -> None:
        self.connections.mark_disconnected(connection_id)

    def get_connection(self, connection_id: uuid.UUID) -> BrokerConnection | None:
        return self.connections.get_by_id(connection_id)

    def get_primary_connection(self, user_id: uuid.UUID) -> BrokerConnection | None:
        return self.connections.get_primary_connection(user_id)

