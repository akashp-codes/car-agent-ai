from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer import Customer


def ensure_customer_exists(db: Session, customer_id: int | None) -> None:
    """Verify an optional customer_id references an existing customer record."""
    if customer_id is None:
        return
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer with id {customer_id} not found.",
        )


def commit_and_refresh(db: Session, instance: object, conflict_detail: str) -> object:
    """Commit the current transaction and refresh instance, rolling back on conflicts."""
    try:
        db.commit()
        db.refresh(instance)
        return instance
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=conflict_detail,
        ) from exc
