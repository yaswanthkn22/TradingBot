from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def configure_sqlite(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def init_db() -> None:
    import app.models  # noqa: F401
    from app.models.strategy_definition import StrategyDefinition

    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        existing = db.get(StrategyDefinition, "NIFTY_POSITIONAL_STRANGLE")
        if not existing:
            default_strat = StrategyDefinition(
                code="NIFTY_POSITIONAL_STRANGLE",
                name="NIFTY Positional Dynamic Short Strangle",
                version="1.0",
                active=True,
                description="Positional short strangle on NIFTY weekly options with dynamic rebalancing and 3-layer risk protection.",
            )
            db.add(default_strat)
            db.commit()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

