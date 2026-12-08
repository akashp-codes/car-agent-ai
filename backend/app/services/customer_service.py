from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.services.common import commit_and_refresh


def create_customer(db: Session, payload: CustomerCreate) -> Customer:
    """Create a new customer while enforcing unique email addresses."""
    if payload.email is not None:
        existing = db.scalar(select(Customer).where(Customer.email == payload.email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A customer with email '{payload.email}' already exists.",
            )

    customer = Customer(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
    )
    db.add(customer)
    return commit_and_refresh(
        db,
        customer,
        conflict_detail="Customer email already exists.",
    )


def list_customers(db: Session, skip: int = 0, limit: int = 100) -> list[Customer]:
    """Return a paginated list of customers ordered by newest first."""
    stmt = select(Customer).order_by(Customer.id.desc()).offset(skip).limit(limit)
    return list(db.scalars(stmt).all())


def get_customer(db: Session, customer_id: int) -> Customer:
    """Fetch a single customer by ID or raise 404."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer with id {customer_id} not found.",
        )
    return customer


def update_customer(db: Session, customer_id: int, payload: CustomerUpdate) -> Customer:
    """Update fields on an existing customer record."""
    customer = get_customer(db, customer_id)
    update_data = payload.model_dump(exclude_unset=True)

    new_email = update_data.get("email")
    if new_email is not None and new_email != customer.email:
        existing = db.scalar(
            select(Customer).where(Customer.email == new_email, Customer.id != customer_id)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A customer with email '{new_email}' already exists.",
            )

    for field, value in update_data.items():
        setattr(customer, field, value)

    return commit_and_refresh(
        db,
        customer,
        conflict_detail="Customer email already exists.",
    )


def delete_customer(db: Session, customer_id: int) -> None:
    """Delete a customer record by ID."""
    customer = get_customer(db, customer_id)
    db.delete(customer)
    db.commit()
