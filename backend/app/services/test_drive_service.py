from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.test_drive_request import TestDriveRequest
from app.schemas.test_drive_request import TestDriveRequestCreate, TestDriveStatus
from app.services.common import commit_and_refresh, ensure_customer_exists


def create_test_drive_request(
    db: Session,
    payload: TestDriveRequestCreate,
) -> TestDriveRequest:
    """Create a new test-drive booking request."""
    ensure_customer_exists(db, payload.customer_id)

    test_drive = TestDriveRequest(
        customer_id=payload.customer_id,
        customer_name=payload.customer_name,
        phone=payload.phone,
        vehicle_model=payload.vehicle_model,
        preferred_date=payload.preferred_date,
        preferred_location=payload.preferred_location,
        status="pending",
    )
    db.add(test_drive)
    return commit_and_refresh(
        db,
        test_drive,
        conflict_detail="Could not create test-drive request.",
    )


def list_test_drive_requests(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    status_filter: TestDriveStatus | None = None,
) -> list[TestDriveRequest]:
    """List test-drive requests with optional status filtering."""
    stmt = select(TestDriveRequest).order_by(TestDriveRequest.id.desc())
    if status_filter is not None:
        stmt = stmt.where(TestDriveRequest.status == status_filter)
    return list(db.scalars(stmt.offset(skip).limit(limit)).all())


def get_test_drive_request(db: Session, request_id: int) -> TestDriveRequest:
    """Fetch a test-drive request by ID or raise 404."""
    test_drive = db.get(TestDriveRequest, request_id)
    if test_drive is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Test-drive request with id {request_id} not found.",
        )
    return test_drive


def update_test_drive_status(
    db: Session,
    request_id: int,
    new_status: TestDriveStatus,
) -> TestDriveRequest:
    """Update the status of a test-drive request."""
    test_drive = get_test_drive_request(db, request_id)
    test_drive.status = new_status
    return commit_and_refresh(
        db,
        test_drive,
        conflict_detail="Could not update test-drive request status.",
    )


def delete_test_drive_request(db: Session, request_id: int) -> None:
    """Delete a test-drive request by ID."""
    test_drive = get_test_drive_request(db, request_id)
    db.delete(test_drive)
    db.commit()
