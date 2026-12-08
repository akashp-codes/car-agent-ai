from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from app.schemas.complaint import ComplaintCreate, ComplaintStatus
from app.services.common import commit_and_refresh, ensure_customer_exists


def create_complaint(db: Session, payload: ComplaintCreate) -> Complaint:
    """Register a new customer complaint."""
    ensure_customer_exists(db, payload.customer_id)

    complaint = Complaint(
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        phone=payload.phone,
        subject=payload.subject,
        description=payload.description,
        status="open",
    )
    db.add(complaint)
    return commit_and_refresh(
        db,
        complaint,
        conflict_detail="Could not register complaint.",
    )


def list_complaints(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    status_filter: ComplaintStatus | None = None,
) -> list[Complaint]:
    """List complaints with optional status filtering."""
    stmt = select(Complaint).order_by(Complaint.id.desc())
    if status_filter is not None:
        stmt = stmt.where(Complaint.status == status_filter)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_complaint(db: Session, complaint_id: int) -> Complaint:
    """Fetch a complaint by ID or raise 404."""
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint with id {complaint_id} not found.",
        )
    return complaint


def update_complaint_status(
    db: Session,
    complaint_id: int,
    new_status: ComplaintStatus,
) -> Complaint:
    """Update the status of an existing complaint."""
    complaint = get_complaint(db, complaint_id)
    complaint.status = new_status
    return commit_and_refresh(
        db,
        complaint,
        conflict_detail="Could not update complaint status.",
    )


def delete_complaint(db: Session, complaint_id: int) -> None:
    """Delete a complaint by ID."""
    complaint = get_complaint(db, complaint_id)
    db.delete(complaint)
    db.commit()
