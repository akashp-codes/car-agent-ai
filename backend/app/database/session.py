from collections.abc import Generator
import logging

from fastapi import HTTPException, status
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


def _create_db_engine(database_url: str):
    """Create a SQLAlchemy engine with appropriate options for Postgres or SQLite."""
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


engine = _create_db_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and handle connection errors cleanly."""
    db: Session | None = None
    try:
        db = SessionLocal()
        # Verify the connection is usable before entering route logic.
        db.execute(text("SELECT 1"))
        yield db
    except HTTPException:
        # Re-raise HTTP errors raised by route handlers without masking them.
        if db is not None:
            db.rollback()
        raise
    except OperationalError as exc:
        if db is not None:
            db.rollback()
        logger.error("Database connection error: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable. Please verify PostgreSQL is running and configured.",
        ) from exc
    except SQLAlchemyError as exc:
        if db is not None:
            db.rollback()
        logger.error("Database transaction error: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A database error occurred while processing the request.",
        ) from exc
    finally:
        if db is not None:
            db.close()
